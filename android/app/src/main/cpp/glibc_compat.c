/*
 * Small glibc compatibility shim for manylinux CPython extension wheels.
 *
 * The wheels on PyPI for aarch64 (astropy, pyerfa, ...) are linked against
 * glibc, but the Android Python runtime uses Bionic libc. Their only missing
 * symbols are a handful of glibc CRT/locale helpers (see
 * tools/fetch_deps.py "patch_manylinux"), so shipping this tiny library and
 * listing it in DT_NEEDED lets the unmodified wheels load on Android.
 *
 * Built by `python tools/fetch_deps.py assemble` with the NDK clang, as
 * jniLibs/libpy.so.
 */
#include <assert.h>
#include <errno.h>
#include <stdlib.h>
#include <sys/auxv.h>

/* glibc calls its errno accessor __errno_location(); Bionic exports
 * __errno(). */
int *__errno_location(void) {
    return __errno();
}

unsigned long __getauxval(unsigned long type) {
    return getauxval(type);
}

void __assert_fail(const char *assertion, const char *file,
                   unsigned int line, const char *function)
{
    (void)assertion;
    __assert2(file, (int)line, function, assertion);
    abort();
}

/* glibc's ctype macros read these tables through pointer-to-pointer
 * accessors. Bionic does not export them. Populate the C-locale tables with
 * the glibc bit layout (the -128..-1 prefix keeps negative indexing safe,
 * with EOF at index -1). */
#define B_TABLE_LEN 384
#define B_OFFSET 128

/* <ctype.h> glibc internal masks (little-endian byte-swapped layout). */
#define GB_UPPER  0x0100
#define GB_LOWER  0x0200
#define GB_ALPHA  0x0400
#define GB_DIGIT  0x0800
#define GB_XDIGIT 0x1000
#define GB_SPACE  0x2000
#define GB_PRINT  0x4000
#define GB_GRAPH  0x8000
#define GB_BLANK  0x0001
#define GB_CNTRL  0x0002
#define GB_PUNCT  0x0004
#define GB_ALNUM  0x0008

static unsigned short ctype_b[B_TABLE_LEN];
static int ctype_lower[B_TABLE_LEN];
static int ctype_upper[B_TABLE_LEN];
static const unsigned short *ctype_b_ptr;
static const int *ctype_lower_ptr;
static const int *ctype_upper_ptr;

__attribute__((constructor))
static void init_ctype_tables(void) {
    for (int i = -B_OFFSET; i < B_TABLE_LEN - B_OFFSET; i++) {
        int idx = i + B_OFFSET;
        int lo = i;
        int up = i;
        unsigned short mask = 0;
        if (i == -1) {
            lo = -1;
            up = -1;
        } else if (i >= 0 && i <= 255) {
            if (i >= 'a' && i <= 'z') {
                mask |= GB_LOWER | GB_ALPHA | GB_ALNUM | GB_GRAPH | GB_PRINT;
                up = i - 32;
            } else if (i >= 'A' && i <= 'Z') {
                mask |= GB_UPPER | GB_ALPHA | GB_ALNUM | GB_GRAPH | GB_PRINT;
                lo = i + 32;
            } else if (i >= '0' && i <= '9') {
                mask |= GB_DIGIT | GB_XDIGIT | GB_ALNUM | GB_GRAPH | GB_PRINT;
            } else if (i == ' ' || i == '\t') {
                mask |= GB_SPACE | GB_BLANK;
                if (i == ' ')
                    mask |= GB_PRINT;
            } else if (i == '\n' || i == '\r' || i == '\f' || i == '\v') {
                mask |= GB_SPACE;
            } else if (i >= 0x20 && i <= 0x7e) {
                mask |= GB_PUNCT | GB_GRAPH | GB_PRINT;
                if (i >= 'A' && i <= 'F')
                    mask |= GB_XDIGIT;
                if (i >= 'a' && i <= 'f')
                    mask |= GB_XDIGIT;
            } else if (i < 0x20 || i == 0x7f) {
                mask |= GB_CNTRL;
            }
        }
        ctype_b[idx] = mask;
        ctype_lower[idx] = lo;
        ctype_upper[idx] = up;
    }
    ctype_b_ptr = &ctype_b[B_OFFSET];
    ctype_lower_ptr = &ctype_lower[B_OFFSET];
    ctype_upper_ptr = &ctype_upper[B_OFFSET];
}

const unsigned short **__ctype_b_loc(void) {
    return &ctype_b_ptr;
}

const int **__ctype_tolower_loc(void) {
    return &ctype_lower_ptr;
}

const int **__ctype_toupper_loc(void) {
    return &ctype_upper_ptr;
}
