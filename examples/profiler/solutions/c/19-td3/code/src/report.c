#include "profiler.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

// Calls `add` for each line of a file with folded stacks: `main;parse;read 42`.
static bool read_folded(const char *path, void (*add)(char *stack, long count, void *context), void *context) {
    FILE *f = fopen(path, "r");
    if (!f) {
        perror(path);
        return false;
    }
    char *line = NULL;
    size_t size = 0;
    while (getline(&line, &size, f) > 0) {
        char *space = strrchr(line, ' '); // names can contain spaces
        if (!space)
            continue;
        *space = 0;
        add(line, atol(space + 1), context);
    }
    free(line);
    fclose(f);
    return true;
}

// --- report: `count` is the total, `extra` is self

static void add_report(char *stack, long count, void *context) {
    struct counts *c = context;
    static struct counts seen; // the number of the last stack with this function
    static long stack_number;
    stack_number++;
    char *frame, *rest = stack, *last = NULL;
    while ((frame = strsep(&rest, ";"))) {
        struct count *s = count_of(&seen, frame);
        if (s->count != stack_number) // count a recursive function once
            count_of(c, frame)->count += count;
        s->count = stack_number;
        last = frame;
    }
    count_of(c, last)->extra += count;
}

static int by_total(const void *a, const void *b) {
    const struct count *x = a, *y = b;
    if (x->count != y->count)
        return x->count > y->count ? -1 : 1;
    if (x->extra != y->extra)
        return x->extra > y->extra ? -1 : 1;
    return strcmp(x->name, y->name);
}

int report_command(const char *path) {
    struct counts c = {0};
    if (!read_folded(path, add_report, &c))
        return 1;
    if (c.used)
        qsort(c.items, c.used, sizeof *c.items, by_total);
    printf("self total function\n");
    for (size_t i = 0; i < c.used; i++)
        printf("%ld %ld %s\n", c.items[i].extra, c.items[i].count, c.items[i].name);
    return 0;
}

// --- flamegraph

struct node {
    char *name;
    long count;
    struct node *children;
    size_t child_count;
};

static void add_node(char *stack, long count, void *context) {
    struct node *n = context;
    n->count += count;
    char *frame, *rest = stack;
    while ((frame = strsep(&rest, ";"))) {
        struct node *child = NULL;
        for (size_t i = 0; i < n->child_count && !child; i++)
            if (!strcmp(n->children[i].name, frame))
                child = &n->children[i];
        if (!child) {
            n->children = grow(n->children, n->child_count, sizeof *n->children);
            child = &n->children[n->child_count++];
            *child = (struct node){.name = strdup(frame)};
        }
        child->count += count;
        n = child;
    }
}

static int by_name(const void *a, const void *b) {
    return strcmp(((const struct node *)a)->name, ((const struct node *)b)->name);
}

static int depth_of(const struct node *n) {
    int deepest = 0;
    for (size_t i = 0; i < n->child_count; i++) {
        int d = depth_of(&n->children[i]);
        deepest = d > deepest ? d : deepest;
    }
    return deepest + 1;
}

static void print_escaped(const char *s, size_t limit) {
    for (; *s && limit--; s++) {
        if (*s == '<')
            printf("&lt;");
        else if (*s == '>')
            printf("&gt;");
        else if (*s == '&')
            printf("&amp;");
        else
            putchar(*s);
    }
}

#define WIDTH 1200.0
#define ROW 18

static void print_children(struct node *n, long total, double x, int y) {
    if (n->child_count)
        qsort(n->children, n->child_count, sizeof *n->children, by_name);
    for (size_t i = 0; i < n->child_count; i++) {
        struct node *c = &n->children[i];
        double width = WIDTH * c->count / total;
        if (width >= 0.5) {
            unsigned hue = 0;
            for (const char *s = c->name; *s; s++)
                hue = hue * 31 + (uint8_t)*s;
            printf("<g><title>");
            print_escaped(c->name, -1);
            printf(" (%ld samples, %.1f%%)</title>", c->count, 100.0 * c->count / total);
            printf("<rect x=\"%.2f\" y=\"%d\" width=\"%.2f\" height=\"%d\" fill=\"hsl(%u,80%%,65%%)\" stroke=\"white\" stroke-width=\"0.5\"/>",
                   x, y, width, ROW, hue % 50);
            size_t letters = width / 7;
            if (letters > 2) {
                printf("<text x=\"%.2f\" y=\"%d\">", x + 3, y + 13);
                print_escaped(c->name, letters - 1);
                printf("</text>");
            }
            printf("</g>\n");
            print_children(c, total, x, y - ROW);
        }
        x += width;
    }
}

int flamegraph_command(const char *path) {
    struct node root = {0};
    if (!read_folded(path, add_node, &root))
        return 1;
    int height = depth_of(&root) * ROW;
    printf("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"%.0f\" height=\"%d\" font-family=\"monospace\" font-size=\"11\">\n", WIDTH, height);
    print_children(&root, root.count, 0, height - ROW);
    printf("</svg>\n");
    return 0;
}

// --- diff: `count` is before, `extra` is after

static void add_self(char *stack, long count, void *context) {
    char *last = strrchr(stack, ';');
    count_of(context, last ? last + 1 : stack)->count += count;
}

struct change {
    const char *name;
    double before, after;
};

static int by_change(const void *a, const void *b) {
    const struct change *x = a, *y = b;
    double p = fabs(x->after - x->before), q = fabs(y->after - y->before);
    return p != q ? (p > q ? -1 : 1) : strcmp(x->name, y->name);
}

int diff_command(const char *before, const char *after) {
    struct counts a = {0}, b = {0};
    if (!read_folded(before, add_self, &a) || !read_folded(after, add_self, &b))
        return 1;
    long total_a = total_of(&a), total_b = total_of(&b);
    if (!total_a || !total_b)
        return fprintf(stderr, "a profile is empty\n"), 1;
    for (size_t i = 0; i < b.used; i++)
        count_of(&a, b.items[i].name)->extra = b.items[i].count;
    struct change *changes = calloc(a.used, sizeof *changes);
    for (size_t i = 0; i < a.used; i++)
        changes[i] = (struct change){a.items[i].name, 100.0 * a.items[i].count / total_a, 100.0 * a.items[i].extra / total_b};
    qsort(changes, a.used, sizeof *changes, by_change);
    for (size_t i = 0; i < a.used; i++)
        printf("%+.1f %.1f%% %.1f%% %s\n", changes[i].after - changes[i].before, changes[i].before, changes[i].after, changes[i].name);
    return 0;
}

// --- topdown

int topdown_command(const char *path) {
    enum { CYCLES, INSTRUCTIONS, ISSUED, RETIRED, NOT_DELIVERED, RECOVERY, EVENTS };
    static const char *names[] = {"cycles", "instructions", "uops_issued.any", "uops_retired.retire_slots",
                                  "idq_uops_not_delivered.core", "int_misc.recovery_cycles"};
    double values[EVENTS];
    bool found[EVENTS] = {0};
    FILE *f = fopen(path, "r");
    if (!f)
        return perror(path), 1;
    char line[1024];
    while (fgets(line, sizeof line, f)) {
        char *rest = line, *value = strsep(&rest, ","), *unit = strsep(&rest, ","), *event = strsep(&rest, ",");
        (void)unit;
        if (!event)
            continue;
        event[strcspn(event, ":\n")] = 0; // cycles:u
        char *end;
        double number = strtod(value, &end);
        for (int i = 0; i < EVENTS; i++)
            if (!strcmp(event, names[i]) && end != value)
                values[i] = number, found[i] = true;
    }
    fclose(f);
    for (int i = 0; i < EVENTS; i++)
        if (!found[i])
            return fprintf(stderr, "no value for %s\n", names[i]), 1;

    double slots = 4 * values[CYCLES];
    const char *kinds[] = {"retiring", "bad speculation", "frontend bound", "backend bound"};
    double shares[4] = {
        values[RETIRED] / slots,
        (values[ISSUED] - values[RETIRED] + 4 * values[RECOVERY]) / slots,
        values[NOT_DELIVERED] / slots,
    };
    shares[3] = 1 - shares[0] - shares[1] - shares[2];
    printf("ipc: %.2f\n", values[INSTRUCTIONS] / values[CYCLES]);
    int largest = 0;
    for (int i = 0; i < 4; i++) {
        printf("%s: %.1f%%\n", kinds[i], 100 * shares[i]);
        largest = shares[i] > shares[largest] ? i : largest;
    }
    printf("verdict: %s\n", kinds[largest]);
    return 0;
}
