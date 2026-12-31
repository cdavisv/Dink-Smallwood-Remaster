#include "DinkCoreModule.h"
#include "Modules/ModuleManager.h"
#include "Runtime/Launch/Resources/Version.h"

DEFINE_LOG_CATEGORY(LogDink);

#if PLATFORM_LINUX && ENGINE_MAJOR_VERSION == 5 && ENGINE_MINOR_VERSION == 8 && ENGINE_PATCH_VERSION == 4
#include "DynamicRHI.h"
#include "Misc/CoreDelegates.h"
#include "Misc/DefinePrivateMemberPtr.h"
#include "RenderingThread.h"
#include "SceneRenderTargetParameters.h"

// UE 5.8.4 SceneTextures.cpp extracts both Depth and PartialDepth but
// FSceneTextureExtracts::Release omits PartialDepth. On indoor exits this
// keeps the last SceneDepthZ alive past Vulkan allocator destruction.
// Remove this workaround when upgrading to an engine with the paired release.
UE_DEFINE_PRIVATE_MEMBER_PTR(TRefCountPtr<IPooledRenderTarget>, GDinkPartialDepth, FSceneTextureExtracts, PartialDepth);

class FDinkCoreModule final : public FDefaultModuleImpl
{
public:
	void StartupModule() override
	{
		PreExit = FCoreDelegates::OnPreExit.AddStatic(&ReleaseFinalDepth);
	}

	void ShutdownModule() override
	{
		FCoreDelegates::OnPreExit.Remove(PreExit);
	}

private:
	static void ReleaseFinalDepth()
	{
		if (!GDynamicRHI || RHIGetInterfaceType() != ERHIInterfaceType::Vulkan) return;
		// After the last view, before the rendering thread and pool shut down.
		ENQUEUE_RENDER_COMMAND(DinkReleasePartialDepth)([](FRHICommandListImmediate&)
		{
			auto& Extracts = const_cast<FSceneTextureExtracts&>(GetSceneTextureExtracts());
			(Extracts.*GDinkPartialDepth).SafeRelease();
		});
	}

	FDelegateHandle PreExit;
};
IMPLEMENT_MODULE(FDinkCoreModule, DinkCore)
#else
IMPLEMENT_MODULE(FDefaultModuleImpl, DinkCore)
#endif
