// Cache replays for the web app: the addresses that a small program reads, which
// the browser plays through a simulated cache and TLB (the same as in sim.h).
// Like the maps in maps.h, they never decide if a stage passes.

#define MAX_READS 2000

static struct replay {
    char label[96];
    uintptr_t reads[MAX_READS];
    int count;
} *replays;
static int replay_count;

static void start_replay(const char *label) {
    if (!replays)
        replays = map_pages(8 * sizeof *replays);
    snprintf(replays[replay_count++].label, sizeof replays->label, "%s", label);
}

static void replay_read(const void *p) {
    struct replay *r = &replays[replay_count - 1];
    if (r->count < MAX_READS)
        r->reads[r->count++] = (uintptr_t)p;
}

static void send_replays(const char *title) {
    sim_load_huge_ranges();
    put("C {\"title\":\"%s\",\"caches\":["
        "{\"name\":\"L1 cache\",\"unit\":\"cache line\",\"line\":64,\"sets\":64,\"places\":8},"
        "{\"name\":\"TLB, 4 KiB pages\",\"unit\":\"page\",\"line\":4096,\"sets\":1,\"places\":64,\"pages\":\"small\"},"
        "{\"name\":\"TLB, 2 MiB pages\",\"unit\":\"huge page\",\"line\":%lu,\"sets\":1,\"places\":32,\"pages\":\"large\"}],\"cases\":[", title, HUGE);
    for (int i = 0; i < replay_count; i++) {
        struct replay *r = &replays[i];
        put("%s{\"label\":\"%s\",\"start\":%lu,\"steps\":[", i ? "," : "", r->label, r->reads[0]);
        for (int k = 1; k < r->count; k++)
            put("%s%ld", k > 1 ? "," : "", (long)(r->reads[k] - r->reads[k - 1]));
        put("],\"large\":\"");
        for (int k = 0; k < r->count; k++)
            put("%d", is_huge(r->reads[k]));
        put("\"}");
    }
    put("]}\n");
}

// --- The programs

static void replay_list(void) {
    enum { N = 400 };
    static void *nodes[N];
    for (int i = 0; i < N; i++) {
        nodes[i] = checked_malloc(48);
        checked_malloc(2000);
    }
    start_replay("Walking through a list of 400 nodes, twice");
    for (int i = 0; i < 2 * N; i++)
        replay_read(nodes[i % N]);
    send_replays("What does the CPU remember of the list?");
}

static void replay_dense(void) {
    static void *blocks[400];
    for (size_t size = 16; size <= 64; size *= 2) {
        char label[64];
        snprintf(label, sizeof label, "Blocks of %zu bytes", size);
        for (int i = 0; i < 400; i++)
            blocks[i] = checked_malloc(size);
        start_replay(label);
        for (int i = 0; i < 400; i++)
            replay_read(blocks[i]);
    }
    send_replays("Reading 400 blocks one after the other");
}

static void replay_order(void) {
    enum { N = 200000, LIST = 1000 };
    void **b = map_pages(N * sizeof *b), *list[LIST];
    for (int i = 0; i < N; i++)
        b[i] = checked_malloc(32);
    start_replay("New memory");
    for (int i = 0; i < LIST; i++)
        replay_read(b[i]);
    SHUFFLE(b, N);
    for (int part = 0; part < 2; part++) {
        for (int i = 0; i < N / 2; i++)
            checked_free(b[part * N / 2 + i]);
        for (int i = 0; i < LIST; i++)
            list[i] = checked_malloc(32);
        start_replay(part ? "After all were freed" : "After half were freed");
        for (int i = 0; i < LIST; i++)
            replay_read(list[i]);
        SHUFFLE(list, LIST);
        for (int i = 0; i < LIST; i++)
            checked_free(list[i]);
    }
    send_replays("Reading 1,000 new blocks of 32 bytes in order");
}

static void replay_colors(void) {
    static const struct { size_t size; int count; const char *name; } cases[] = {
        {1024, 256, "256 x 1 KiB"}, {4096, 256, "256 x 4 KiB"}, {16384, 128, "128 x 16 KiB"}, {262144, 64, "64 x 256 KiB"}, {1048576, 64, "64 x 1 MiB"}};
    static void *buffers[256];
    for (size_t c = 0; c < COUNT(cases); c++) {
        for (int i = 0; i < cases[c].count; i++)
            buffers[i] = checked_malloc(cases[c].size);
        start_replay(cases[c].name);
        for (int i = 0; i < 4 * cases[c].count; i++)
            replay_read(buffers[i % cases[c].count]);
    }
    send_replays("Reading the first bytes of each buffer, 4 times");
}

static void replay_huge(void) {
    enum { N = 500000 };
    void **nodes = map_pages(N * sizeof *nodes);
    for (int i = 0; i < N; i++)
        nodes[i] = checked_malloc(64);
    start_replay("1,000 random blocks out of 500,000");
    for (int i = 0; i < 1000; i++)
        replay_read(nodes[below(N)]);
    send_replays("Reading random blocks in 31 MiB");
}

static void replay_reset(void) {
    need_arenas();
    arena_reset_ = need("arena_reset");
    void *arena = new_arena();
    for (int i = 0; i < 20; i++) { // warm-up
        for (int k = 0; k < 60; k++)
            arena_block(arena, request_size());
        arena_reset_(arena);
    }
    start_replay("5 requests with 60 blocks each, and arena_reset after each one");
    for (int i = 0; i < 5; i++) {
        for (int k = 0; k < 60; k++) {
            struct block b = arena_block(arena, request_size());
            for (size_t at = 0; at < b.size; at += 64)
                replay_read(b.p + at);
        }
        arena_reset_(arena);
    }
    send_replays("Does each request find its memory in the cache?");
}
