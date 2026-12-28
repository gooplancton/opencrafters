// Memory maps for the web app: small programs that show where blocks end up.
// They run in addition to the tests, and never decide if a stage passes.
//
// A map has cells (a cache line, for example) grouped into tiles (a page). It
// goes to tester.py as a line of JSON. The README explains the format.

struct placed { uintptr_t address; size_t size; int kind; };

static struct snapshot {
    char label[128], note[160];
    struct placed *blocks;
    size_t count;
} snapshots[10];
static int snapshot_count;

#define MAX_TILES 64

static size_t distinct(uintptr_t *a, size_t n);

// Remembers where blocks are now. The note says how many tiles they use.
static void take_snapshot(const char *label, const struct placed *blocks, size_t count, size_t tile, const char *tile_name) {
    struct snapshot *s = &snapshots[snapshot_count++];
    snprintf(s->label, sizeof s->label, "%s", label);
    s->blocks = map_pages((count + 1) * sizeof *blocks);
    memcpy(s->blocks, blocks, count * sizeof *blocks);
    s->count = count;
    size_t entries = 0, bytes = 0;
    for (size_t i = 0; i < count; i++) {
        entries += (blocks[i].address + blocks[i].size - 1) / tile - blocks[i].address / tile + 1;
        bytes += blocks[i].size;
    }
    uintptr_t *tiles = map_pages((entries + 1) * sizeof *tiles);
    entries = 0;
    for (size_t i = 0; i < count; i++)
        for (uintptr_t t = blocks[i].address / tile; t <= (blocks[i].address + blocks[i].size - 1) / tile; t++)
            tiles[entries++] = t;
    size_t used = distinct(tiles, entries);
    if (count)
        snprintf(s->note, sizeof s->note, "%s block%s on %s %s, which are %.0f%% full", num(count), count == 1 ? "" : "s", num(used), tile_name, 100.0 * bytes / used / tile);
    else
        snprintf(s->note, sizeof s->note, "No blocks");
}

static void put(const char *format, ...) {
    static char *text;
    static size_t used;
    if (!text)
        text = map_pages(1 << 20);
    va_list args;
    va_start(args, format);
    used += vsnprintf(text + used, (1 << 20) - used, format, args);
    va_end(args);
    if (used > (1 << 20) - 4096 || strchr(format, '\n')) {
        for (size_t at = 0; at < used;) {
            ssize_t n = write(1, text + at, used - at);
            if (n <= 0)
                _exit(3);
            at += n;
        }
        used = 0;
    }
}

enum { USE = 1, ORDER = 2, PER_CELL = 4, KIND = 8 };

static char digit(double share) { // 0 to 1 as one of 36 characters
    int v = share * 35 + 0.5;
    return "0123456789abcdefghijklmnopqrstuvwxyz"[v < 0 ? 0 : v > 35 ? 35 : v];
}

static void put_layer(const char *cells, size_t n, const char *before) { put("%s\"%.*s\"", before, (int)n, cells); }

// kinds: JSON for the names of the kinds, only needed for KIND. A cell with several kinds
// is marked if there's a name for that ("several"). Otherwise the first kind wins.
static void send_map(const char *title, size_t cell, size_t tile, int columns, int layers, const char *kinds) {
    // Which tiles to show: those of the first blocks of each snapshot.
    uintptr_t tiles[MAX_TILES];
    size_t tile_count = 0, longest = 0;
    int complete = 1;
    for (int s = 0; s < snapshot_count; s++)
        longest = snapshots[s].count > longest ? snapshots[s].count : longest;
    for (size_t i = 0; i < longest && complete; i++)
        for (int s = 0; s < snapshot_count; s++) {
            if (i >= snapshots[s].count)
                continue;
            struct placed *b = &snapshots[s].blocks[i];
            for (uintptr_t t = b->address / tile; t <= (b->address + b->size - 1) / tile; t++) {
                size_t k = 0;
                while (k < tile_count && tiles[k] != t)
                    k++;
                if (k == tile_count && tile_count < MAX_TILES)
                    tiles[tile_count++] = t;
                else if (k == tile_count)
                    complete = 0;
            }
        }
    sort_words(tiles, tile_count);

    put("M {\"title\":\"%s\",\"cell\":%zu,\"tile\":%zu,\"columns\":%d,\"complete\":%s,\"layers\":[", title, cell, tile, columns, complete ? "true" : "false");
    const char *comma = "";
    if (layers & KIND)
        put("%s", kinds), comma = ",";
    if (layers & PER_CELL)
        put("%s{\"name\":\"Blocks per cache line\",\"type\":\"scale\",\"top\":4,\"unit\":\" blocks\"}", comma), comma = ",";
    if (layers & ORDER)
        put("%s{\"name\":\"Order of allocation\",\"type\":\"scale\",\"top\":100,\"unit\":\"%% of the way through\",\"low\":\"first\",\"high\":\"last\"}", comma), comma = ",";
    if (layers & USE)
        put("%s{\"name\":\"In use\",\"type\":\"scale\",\"top\":100,\"unit\":\"%% in use\"}", comma);
    put("],\"frames\":[");

    size_t per_tile = tile / cell, total = tile_count * per_tile;
    struct info { uint32_t used, blocks, order; int kind; } *cells = map_pages(total * sizeof *cells + 1);
    char *text = map_pages(per_tile + 1);
    for (int s = 0; s < snapshot_count; s++) {
        struct snapshot *snap = &snapshots[s];
        memset(cells, 0, total * sizeof *cells);
        for (size_t i = 0; i < snap->count; i++) {
            struct placed *b = &snap->blocks[i];
            uintptr_t end = b->address + b->size;
            for (uintptr_t c = b->address / cell; c * cell < end; c++) {
                size_t lo = 0, hi = tile_count;
                uintptr_t t = c / per_tile;
                while (lo < hi) {
                    size_t middle = (lo + hi) / 2;
                    if (tiles[middle] < t)
                        lo = middle + 1;
                    else
                        hi = middle;
                }
                if (lo == tile_count || tiles[lo] != t)
                    continue;
                struct info *info = &cells[lo * per_tile + c % per_tile];
                uintptr_t from = c * cell > b->address ? c * cell : b->address, to = (c + 1) * cell < end ? (c + 1) * cell : end;
                if (!info->blocks)
                    info->order = i, info->kind = b->kind;
                else if (info->kind != b->kind)
                    info->kind = strstr(kinds ? kinds : "", "\"several\"") ? 35 : info->kind < b->kind ? info->kind : b->kind;
                info->blocks++;
                info->used += to - from;
            }
        }
        put("%s{\"label\":\"%s\",\"note\":\"%s\",\"tiles\":{", s ? "," : "", snap->label, snap->note);
        comma = "";
        for (size_t t = 0; t < tile_count; t++) {
            struct info *c = &cells[t * per_tile];
            int any = 0;
            for (size_t k = 0; k < per_tile; k++)
                any |= c[k].blocks > 0;
            if (!any)
                continue;
            put("%s\"%#lx\":[", comma, tiles[t] * tile);
            comma = ",";
            const char *before = "";
#define LAYER(flag, value)                                 \
    if (layers & flag) {                                   \
        for (size_t k = 0; k < per_tile; k++)              \
            text[k] = c[k].blocks ? (value) : '.';         \
        put_layer(text, per_tile, before), before = ",";   \
    }
            LAYER(KIND, c[k].kind == 35 ? 'z' : '0' + c[k].kind)
            LAYER(PER_CELL, digit(c[k].blocks / 4.0))
            LAYER(ORDER, digit(snap->count > 1 ? (double)c[k].order / (snap->count - 1) : 0))
            LAYER(USE, digit((double)c[k].used / cell))
            put("]");
        }
        put("}}");
    }
    put("]}\n");
}

// Two blocks that overlap, for the failure message.
static void show_overlap(const struct block *a, const struct block *b) {
    uintptr_t x = (uintptr_t)a->p, y = (uintptr_t)b->p, at = x > y ? x : y;
    uintptr_t from = (at & ~4095ul) - 4096, to = from + 3 * 4096;
    struct placed two[2] = {{x, a->size, 0}, {y, b->size, 1}};
    for (int i = 0; i < 2; i++) {
        uintptr_t start = two[i].address, end = start + two[i].size;
        start = start < from ? from : start, end = end > to ? to : end;
        two[i].address = start, two[i].size = end - start;
    }
    snapshot_count = 0;
    take_snapshot("The two blocks", two, 2, 4096, "pages");
    snprintf(snapshots[0].note, sizeof snapshots[0].note, "The new block has %s bytes, the one in use %s", num(a->size), num(b->size));
    send_map("The blocks that overlap", 16, 4096, 64, KIND,
             "{\"name\":\"Block\",\"type\":\"kinds\",\"labels\":[\"the new block\",\"the block in use\"],\"several\":\"both\"}");
}

// --- The programs

static struct placed place(size_t size, int kind) { return (struct placed){(uintptr_t)checked_malloc(size), size, kind}; }

static void free_placed(struct placed *b, size_t n) {
    for (size_t i = 0; i < n; i++)
        checked_free((void *)b[i].address);
}

static void map_split(void) {
    static struct placed old[160], new[1200];
    for (int i = 0; i < 160; i++)
        old[i] = place(1000, 0);
    take_snapshot("160 blocks of 1,000 bytes", old, 160, 4096, "pages");
    free_placed(old, 160);
    take_snapshot("All of them are freed", old, 0, 4096, "pages");
    static const int steps[] = {400, 1200};
    for (int s = 0, i = 0; s < 2; s++) {
        for (; i < steps[s]; i++)
            new[i] = place(100, 0);
        take_snapshot(s ? "1,200 new blocks of 100 bytes" : "400 new blocks of 100 bytes", new, steps[s], 4096, "pages");
    }
    send_map("Do new blocks fit where the old ones were?", 64, 4096, 64, USE, NULL);
}

static void map_merge(void) {
    enum { N = 3200 };
    static struct placed small[N], large[1];
    for (int i = 0; i < N; i++)
        small[i] = place(64, 0);
    take_snapshot("3,200 blocks of 64 bytes", small, N, 4096, "pages");
    SHUFFLE(small, N);
    free_placed(small, N / 2);
    take_snapshot("Half of them are freed, in random order", small + N / 2, N / 2, 4096, "pages");
    free_placed(small + N / 2, N / 2);
    take_snapshot("All of them are freed", small, 0, 4096, "pages");
    large[0] = place(120000, 0);
    take_snapshot("One new block of 120,000 bytes", large, 1, 4096, "pages");
    send_map("Do small free blocks become a large one?", 64, 4096, 64, USE, NULL);
}

static void map_kinds(void) {
    static struct placed b[200];
    for (int i = 0; i < 200; i++)
        b[i] = i % 2 ? place(2000, 1) : place(48, 0);
    take_snapshot("100 nodes of 48 bytes, and a block of 2,000 bytes after each", b, 200, 4096, "pages");
    static struct placed nodes[100];
    for (int i = 0; i < 100; i++)
        nodes[i] = b[2 * i];
    take_snapshot("Only the nodes: every page here costs a TLB entry", nodes, 100, 4096, "pages");
    send_map("Where are the nodes of the list?", 64, 4096, 64, KIND | USE,
             "{\"name\":\"Kind of block\",\"type\":\"kinds\",\"labels\":[\"node of the list\",\"block of 2,000 bytes\"]}");
}

static void map_dense(void) {
    static struct placed b[600];
    for (size_t size = 16; size <= 64; size += 16) {
        char label[64];
        snprintf(label, sizeof label, "600 blocks of %zu bytes", size);
        for (int i = 0; i < 600; i++)
            b[i] = place(size, 0);
        take_snapshot(label, b, 600, 4096, "pages");
    }
    send_map("How many blocks share a cache line?", 64, 4096, 64, PER_CELL | USE, NULL);
}

static void map_order(void) {
    enum { N = 4000, LIST = 2000 };
    static struct placed b[N], list[LIST];
    for (int i = 0; i < N; i++)
        b[i] = place(32, 0);
    take_snapshot("4,000 blocks of 32 bytes", b, N, 4096, "pages");
    SHUFFLE(b, N);
    free_placed(b, N / 2);
    for (int i = 0; i < LIST; i++)
        list[i] = place(32, 0);
    take_snapshot("Half were freed in random order. 2,000 new blocks take their place", list, LIST, 4096, "pages");
    free_placed(b + N / 2, N / 2);
    SHUFFLE(list, LIST);
    free_placed(list, LIST);
    for (int i = 0; i < LIST; i++)
        list[i] = place(32, 0);
    take_snapshot("All were freed in random order. 2,000 new blocks take their place", list, LIST, 4096, "pages");
    send_map("In which order does malloc hand out memory?", 64, 4096, 64, ORDER | USE, NULL);
}

static int thin_out(void **live, int peak, int group, int percent);

static void map_fullest(void) {
    enum { PEAK = 400000 };
    void **live = map_pages(PEAK * sizeof *live);
    struct placed *b = map_pages(PEAK * sizeof *b);
    int *sizes = map_pages(PEAK * sizeof *sizes);
    int n = thin_out(live, PEAK, 500, 10);
#define SNAP(label)                                                              \
    for (int i = 0; i < n; i++)                                                  \
        b[i] = (struct placed){(uintptr_t)live[i], sizes[i] ? sizes[i] : 64, 0}; \
    take_snapshot(label, b, n, HUGE, "huge pages")
    SNAP("After a peak of 400,000 blocks of 64 bytes, 10% are left");
    static const size_t next[] = {80, 96, 112, 128};
    for (int s = 0; s < 4; s++) {
        char label[96];
        snprintf(label, sizeof label, "300,000 random blocks were replaced by blocks of %zu bytes", next[s]);
        for (int i = 0; i < 300000; i++) {
            int k = below(n);
            checked_free(live[k]);
            live[k] = checked_malloc(sizes[k] = next[s]);
        }
        SNAP(label);
    }
    send_map("Does memory become compact again?", 4096, HUGE, 128, USE, NULL);
}

#define MAP_TEAM 3
#define MAP_SHARE 200
static pthread_barrier_t map_turn;
static struct placed map_owned[MAP_TEAM * MAP_SHARE];

static void *map_trade(void *arg) {
    int me = (uintptr_t)arg;
    for (int i = 0; i < MAP_SHARE * MAP_TEAM; i++) { // one thread at a time
        pthread_barrier_wait(&map_turn);
        if (i % MAP_TEAM == me) {
            checked_free((void *)map_owned[i].address);
            map_owned[i] = place(24, me);
        }
    }
    pthread_barrier_wait(&map_turn);
    return NULL;
}

static void map_owners(void) {
    enum { N = MAP_TEAM * MAP_SHARE };
    for (int i = 0; i < N; i++)
        map_owned[i] = place(24, i % MAP_TEAM);
    take_snapshot("The main thread deals out 600 blocks of 24 bytes to 3 threads", map_owned, N, 4096, "pages");
    pthread_barrier_init(&map_turn, NULL, MAP_TEAM);
    pthread_t t[MAP_TEAM];
    for (int i = 0; i < MAP_TEAM; i++)
        if (pthread_create(&t[i], NULL, map_trade, (void *)(uintptr_t)i))
            fail("The tester couldn't create a thread");
    for (int i = 0; i < MAP_TEAM; i++)
        pthread_join(t[i], NULL);
    take_snapshot("Each thread has freed its blocks, and allocated its own", map_owned, N, 4096, "pages");
    send_map("Which threads use which cache lines?", 64, 4096, 64, KIND | USE,
             "{\"name\":\"Used by\",\"type\":\"kinds\",\"labels\":[\"thread 1\",\"thread 2\",\"thread 3\"],\"several\":\"several threads (false sharing)\"}");
}
