using System;
using System.Runtime.InteropServices;
using HarmonyLib;

namespace PentimentVoice;

/// <summary>
/// The mod loader hooks a function inside the game that supplies default values for made-up enums. Nothing
/// here makes any, and in this game the hook crashes: clicking an underlined name in a speech bubble closed the
/// game. So the hook is taken out again.
/// </summary>
internal static class LoaderFix
{
    [DllImport("dobby", EntryPoint = "DobbyDestroy", CallingConvention = CallingConvention.Cdecl)]
    private static extern int DobbyDestroy(IntPtr target);

    internal static void Apply()
    {
        try
        {
            var helpers = AccessTools.TypeByName("Il2CppInterop.Runtime.Injection.InjectorHelpers");
            var hook = AccessTools.Field(helpers, "GetFieldDefaultValueHook").GetValue(null);
            // The hook keeps a delegate made from the address it was put on.
            var method = (Delegate)AccessTools.Field(hook.GetType(), "_method").GetValue(hook);
            if (method == null) return;
            var target = Marshal.GetFunctionPointerForDelegate(method);
            var game = GetModuleHandleW("GameAssembly.dll");
            var before = Bytes(target);
            if (Environment.GetEnvironmentVariable("PENTIMENT_VOICE_KEEP_HOOK") == "1")
            {
                Plugin.Logger.LogInfo($"loader hook left on at +{(long)target - (long)game:X}: {before}");
                return;
            }
            var result = DobbyDestroy(target);
            Plugin.Logger.LogInfo($"loader hook removed ({result}) at +{(long)target - (long)game:X}: {before} -> {Bytes(target)}");
        }
        catch (Exception e) { Plugin.Logger.LogError($"loader hook still on: {e}"); }
    }

    [DllImport("kernel32", CharSet = CharSet.Unicode)]
    private static extern IntPtr GetModuleHandleW(string name);

    private static string Bytes(IntPtr at)
    {
        var b = new byte[16];
        Marshal.Copy(at, b, 0, b.Length);
        return BitConverter.ToString(b);
    }
}
