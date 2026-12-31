using UnrealBuildTool;

public class Horo : ModuleRules
{
    public Horo(ReadOnlyTargetRules Target) : base(Target)
    {
        bUseUnity = false;
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "InputCore", "Slate", "SlateCore", "Json", "AnimationCore", "RenderCore", "RHI"
        });
    }
}