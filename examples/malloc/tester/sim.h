// A simulated L1 data cache and data TLB. Simulating them, instead of reading
// hardware counters, gives the same numbers on every machine.
//
//   L1:  32 KiB, 64-byte lines, 8 ways, 64 sets
//   TLB: 64 entries for 4 KiB pages and 32 for 2 MiB pages, fully associative
//
// Both replace the entry that was used least recently.

#define WAYS 8
#define SETS 64

struct lru { uintptr_t tag[64]; uint64_t used[64]; };

static struct {
    struct lru sets[SETS], small, huge;
    uint64_t clock;
    long accesses, cache_misses, tlb_misses;
} sim;

static int lru_miss(struct lru *l, int n, uintptr_t tag) {
    int oldest = 0;
    sim.clock++;
    for (int i = 0; i < n; i++) {
        if (l->used[i] && l->tag[i] == tag) {
            l->used[i] = sim.clock;
            return 0;
        }
        if (l->used[i] < l->used[oldest])
            oldest = i;
    }
    l->tag[oldest] = tag;
    l->used[oldest] = sim.clock;
    return 1;
}

// Memory that madvise(MADV_HUGEPAGE) was called for, or that was mapped with MAP_HUGETLB.
static struct { uintptr_t start, end; } *huge_ranges;
static int huge_count;

static void sim_load_huge_ranges(void) {
    size_t cap = 64 << 20, len = 0;
    char *text = map_pages(cap);
    int fd = open("/proc/self/smaps", O_RDONLY);
    for (ssize_t n; (n = read(fd, text + len, cap - 1 - len)) > 0;)
        len += n;
    close(fd);
    text[len] = 0;
    huge_ranges = map_pages(16 << 20);
    uintptr_t start = 0, end = 0;
    for (char *line = text; line && *line;) {
        char *next = strchr(line, '\n');
        if (next)
            *next++ = 0;
        unsigned long a, b;
        if (((*line >= '0' && *line <= '9') || (*line >= 'a' && *line <= 'f')) && sscanf(line, "%lx-%lx ", &a, &b) == 2)
            start = a, end = b;
        else if (!strncmp(line, "VmFlags:", 8) && (strstr(line, " hg") || strstr(line, " ht"))) {
            if (huge_count && huge_ranges[huge_count - 1].end == start)
                huge_ranges[huge_count - 1].end = end;
            else
                huge_ranges[huge_count].start = start, huge_ranges[huge_count++].end = end;
        }
        line = next;
    }
    munmap(text, cap);
}

static int is_huge(uintptr_t addr) {
    uintptr_t start = addr & ~(uintptr_t)(HUGE - 1);
    int lo = 0, hi = huge_count;
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (huge_ranges[mid].end <= start)
            lo = mid + 1;
        else
            hi = mid;
    }
    return lo < huge_count && huge_ranges[lo].start <= start && start + HUGE <= huge_ranges[lo].end;
}

static void sim_reset(void) { memset(&sim, 0, sizeof sim); }

// Forgets the counts, but not what's in the cache.
static void sim_restart(void) { sim.accesses = sim.cache_misses = sim.tlb_misses = 0; }

static void sim_touch(const void *p) {
    uintptr_t a = (uintptr_t)p;
    sim.accesses++;
    sim.cache_misses += lru_miss(&sim.sets[a / 64 % SETS], WAYS, a / 64);
    if (huge_count && is_huge(a))
        sim.tlb_misses += lru_miss(&sim.huge, 32, a / HUGE);
    else
        sim.tlb_misses += lru_miss(&sim.small, 64, a / 4096);
}
