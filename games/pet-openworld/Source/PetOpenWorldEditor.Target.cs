using UnrealBuildTool;
using System.Collections.Generic;

public class PetOpenWorldEditorTarget : TargetRules
{
	public PetOpenWorldEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.V8;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_9;
		ExtraModuleNames.Add("PetOpenWorld");
	}
}
