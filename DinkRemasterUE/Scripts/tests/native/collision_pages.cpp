// Exercise the actual Linux residency helper on one private temporary file.
#include "../../../Plugins/DinkNarrative/Source/DinkNarrative/Private/DinkCollisionPages.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <sys/resource.h>

int main()
{
    char Path[] = "/tmp/dink-resident-XXXXXX";
    const int File = mkstemp(Path);
    assert(File >= 0);
    const long Page = sysconf(_SC_PAGESIZE);
    constexpr long Limit = 2 * 1024 * 1024;
    assert(Page > 0 && ftruncate(File, Limit) == 0);
    struct rlimit Budget{};
    assert(getrlimit(RLIMIT_MEMLOCK, &Budget) == 0);
    {
        FDinkCollisionPages Pages;
        assert(!Pages.Pin(Path, -1, 4));
        assert(!Pages.Pin(Path, 0, 0));
        assert(!Pages.Pin(Path, Limit - 1, 2));
        assert(!Pages.Pin(Path, std::numeric_limits<int64_t>::max(), 1));
        assert(!Pages.Pin(Path, 0, std::numeric_limits<int64_t>::max()));
        assert(Pages.Bytes() == 0);
        if (Budget.rlim_cur >= static_cast<rlim_t>(2 * Page))
        {
            assert(Pages.Pin(Path, Page - 1, 2));
            assert(Pages.Bytes() == 2 * Page);
            assert(!Pages.Pin(Path, 0, Limit));
            char Byte = 0;
            assert(pwrite(File, "x", 1, Page) == 1);
            assert(pread(File, &Byte, 1, Page) == 1 && Byte == 'x');
        }
    }
    // Limit changes affect this child process only.
    Budget.rlim_cur = 0;
    assert(setrlimit(RLIMIT_MEMLOCK, &Budget) == 0);
    FDinkCollisionPages Denied;
    assert(!Denied.Pin(Path, 0, 1));
    assert(Denied.Bytes() == 0);
    assert(unlink(Path) == 0);
    assert(!Denied.Pin(Path, 0, 1));
    close(File);
    puts("PASS collision page budget and fallback");
}
