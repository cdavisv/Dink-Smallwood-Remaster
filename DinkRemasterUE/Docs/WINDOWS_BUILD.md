# Building the Windows version

Nobody has done this yet (31 December 2026). Unreal cannot build a Windows game on Linux, so it needs a Windows machine. In the project itself nothing
is known to stand in the way: the Linux-only code is fenced off, DirectX 12 with shader model 6 is configured, and no file names clash.

1. On Windows install Unreal Engine 5.8 (Epic Games Launcher) and Visual Studio with "Game development with C++". Leave about 150 GB free.
2. Copy the **whole project folder** from the Linux machine, not a Git checkout: the world map (`Content/Dink/_Generated`), its collision
   (`Content/Dink/RuntimeHardnessV1`), `Content/Characters` and `Content/Input` are not in Git. Leave out `Saved`, `Intermediate`, `DerivedDataCache`,
   `Binaries` and the same folders inside `Plugins/*`. Use a short path such as `D:\Dink`: some file names are long.
3. Run `powershell -ExecutionPolicy Bypass -File Scripts\package_windows.ps1 -Stage D:\DinkStage`. The first run compiles all shaders and may take hours.
4. The game is `D:\DinkStage\Windows\DinkRemaster.exe`.

Then check by hand: first start with the age notice, New Game, talking to Mother, leaving the house, a fight, saving at a save machine, quitting,
Continue; the same once with a gamepad; sound; and the frame rate on Low, Medium and High. The page fault warm-up in
`DinkRuntimeHardnessWorldSubsystem.cpp` exists on Linux only, so watch for a pause when a new screen is entered.
