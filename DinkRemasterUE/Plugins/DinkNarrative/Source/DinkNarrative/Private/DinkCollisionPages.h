#pragma once

#include <cstdint>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

// Linux file-backed pages only. Never expose the mapping to the reader. Unreal
// still opens the current file and verifies its contents on every admission.
class FDinkCollisionPages
{
public:
    FDinkCollisionPages() = default;
    FDinkCollisionPages(const FDinkCollisionPages&) = delete;
    FDinkCollisionPages& operator=(const FDinkCollisionPages&) = delete;
    ~FDinkCollisionPages()
    {
        // Unmapping also releases the lock, including on partial warmups.
        for (const auto& Region : Regions) munmap(Region.Address, Region.Size);
    }

    bool Pin(const char* Path, int64_t Offset, int64_t Length)
    {
        if (PageSize <= 0 || Offset < 0 || Length <= 0 || Length > Limit) return false;
        const int64_t Start = Offset - Offset % PageSize;
        const int64_t Pages = (Offset - Start + Length + PageSize - 1) / PageSize;
        const int64_t Size = Pages * PageSize;
        if (Size > Limit - Locked) return false;

        const int File = open(Path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        if (File < 0) return false;
        struct stat Info{};
        void* Address = MAP_FAILED;
        if (fstat(File, &Info) == 0 && S_ISREG(Info.st_mode) && Offset <= Info.st_size - Length)
            Address = mmap(nullptr, Size, PROT_READ, MAP_SHARED, File, Start);
        close(File);
        if (Address == MAP_FAILED) return false;
        if (mlock(Address, Size) != 0)
        {
            munmap(Address, Size);
            return false;
        }
        Regions.push_back({Address, static_cast<size_t>(Size)});
        Locked += Size;
        return true;
    }

    int64_t Bytes() const { return Locked; }

private:
    struct FRegion { void* Address; size_t Size; };
    static constexpr int64_t Limit = 2 * 1024 * 1024;
    const int64_t PageSize = sysconf(_SC_PAGESIZE);
    int64_t Locked = 0;
    std::vector<FRegion> Regions;
};
