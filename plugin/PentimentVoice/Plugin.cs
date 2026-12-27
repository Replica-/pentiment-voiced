using System;
using System.Collections.Generic;
using System.IO;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using Game;
using Game.UI;
using HarmonyLib;
using OEIFormats.FlowCharts;
using UnityEngine;

namespace PentimentVoice;

[BepInPlugin("local.pentiment.voice", "Pentiment Voice", "0.1.0")]
public class Plugin : BasePlugin
{
    internal static ManualLogSource Logger;
    internal static ConfigEntry<float> Volume;
    internal static ConfigEntry<bool> VoicePlayer;
    internal static ConfigEntry<bool> LogNodes;
    internal static string VoiceDir;

    public override void Load()
    {
        Logger = Log;
        Volume = Config.Bind("Audio", "Volume", 1.0f, "Voice volume, 0 to 1");
        VoicePlayer = Config.Bind("Audio", "VoicePlayerLines", true, "Also speak the replies you choose");
        LogNodes = Config.Bind("Debug", "LogNodes", false, "Log every dialogue node and its expected file");
        var dir = Config.Bind("Audio", "VoiceFolder", "../voices/lines",
            "Folder with <conversation>/<node>.ogg, relative to the launch folder").Value;
        VoiceDir = Path.GetFullPath(Path.Combine(Paths.GameRootPath, dir));

        AddComponent<VoicePlayer>();
        new Harmony("local.pentiment.voice").PatchAll(typeof(Hooks));
        if (SelfTest.Active) LogNodes.Value = true;
        if (SelfTest.Active) new Harmony("local.pentiment.voice.test").PatchAll(typeof(NoSaves));
        Log.LogInfo($"Voices: {VoiceDir} (exists: {Directory.Exists(VoiceDir)})");
    }
}

internal static class Hooks
{
    [HarmonyPostfix]
    [HarmonyPatch(typeof(ConversationDisplay), nameof(ConversationDisplay.HandleNewNodeTransitioned))]
    private static void NodeEntered(ConversationDisplay __instance, FlowChartNode obj)
    {
        try
        {
            var conv = __instance.FlowChartPlayer?.FlowChart?.TryCast<Conversation>();
            if (conv == null || obj == null) return;
            var kind = obj.GetIl2CppType().Name;
            if (kind != "TalkNode" && kind != "PlayerResponseNode") return;
            VoicePlayer.Instance?.Enter(conv.StringTableName, obj.NodeID, kind == "PlayerResponseNode");
        }
        catch (Exception e) { Plugin.Logger.LogError(e); }
    }

    [HarmonyPostfix]
    [HarmonyPatch(typeof(ConversationDisplay), nameof(ConversationDisplay.EndFlowChart))]
    private static void Ended() => VoicePlayer.Instance?.ConversationEnded();
}

public class VoicePlayer : MonoBehaviour
{
    internal static VoicePlayer Instance;
    private AudioSource _source;
    private AudioClip _clip;
    private string _queued;
    private bool _playingReply;

    public VoicePlayer(IntPtr ptr) : base(ptr) { }

    private void Awake()
    {
        Instance = this;
        _source = gameObject.AddComponent<AudioSource>();
        _source.spatialBlend = 0f;
        _source.playOnAwake = false;
        _source.ignoreListenerPause = true;
    }

    private void Update()
    {
        if (_queued != null && !_source.isPlaying)
        {
            var next = _queued;
            _queued = null;
            Play(next);
        }
        SelfTest.Tick();
        Demo.Tick();
    }

    internal void Enter(string table, int node, bool reply)
    {
        var file = Path.Combine(Plugin.VoiceDir, table.ToLowerInvariant().Replace('/', Path.DirectorySeparatorChar), node + ".ogg");
        var exists = File.Exists(file) && (!reply || Plugin.VoicePlayer.Value);
        Demo.NodeEntered(node);
        if (Plugin.LogNodes.Value) Plugin.Logger.LogInfo($"node {table}/{node} reply={reply} voiced={exists}");

        // The answer to a chosen reply arrives while the reply is still being spoken: let it finish.
        if (!reply && _playingReply && _source.isPlaying)
        {
            _queued = exists ? file : null;
            _playingReply = false;
            return;
        }
        _queued = null;
        _source.Stop();
        _playingReply = reply && exists;
        if (exists) Play(file);
    }

    internal void ConversationEnded() => _queued = null;

    internal bool IsPlaying => _source.isPlaying;

    private void Play(string file)
    {
        try
        {
            var (samples, channels, rate) = Decode(file);
            if (_clip != null) Destroy(_clip);
            _clip = AudioClip.Create(Path.GetFileName(file), samples.Length / channels, channels, rate, false);
            _clip.SetData(samples, 0);
            _source.clip = _clip;
            _source.volume = Application.isBatchMode ? 0f : Mathf.Clamp01(Plugin.Volume.Value);
            _source.Play();
            if (Plugin.LogNodes.Value)
                Plugin.Logger.LogInfo($"playing at={DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()} {file} length={_clip.length:0.00}s isPlaying={_source.isPlaying}");
        }
        catch (Exception e) { Plugin.Logger.LogError($"{file}: {e}"); }
    }

    private static (float[], int, int) Decode(string file)
    {
        using var reader = new NVorbis.VorbisReader(file);
        var all = new List<float>((int)reader.TotalSamples * reader.Channels);
        var buf = new float[8192 * reader.Channels];
        int n;
        while ((n = reader.ReadSamples(buf, 0, buf.Length)) > 0)
            for (var i = 0; i < n; i++) all.Add(buf[i]);
        return (all.ToArray(), reader.Channels, reader.SampleRate);
    }
}

/// <summary>Applied only during a self-test, so it can never write to the user's saves.</summary>
internal static class NoSaves
{
    [HarmonyPrefix]
    [HarmonyPatch(typeof(GameState), nameof(GameState.SaveGame))]
    private static bool SkipSave()
    {
        Plugin.Logger.LogInfo("selftest: save blocked");
        return false;
    }
}

/// <summary>Set PENTIMENT_VOICE_TEST=conversationGuid:node:conversationKey to start a conversation unattended.</summary>
internal static class SelfTest
{
    private static readonly string Spec = Environment.GetEnvironmentVariable("PENTIMENT_VOICE_TEST");
    private static bool _done;
    private static float _next = 10f;
    private static string _scene;
    private static bool _newGame;
    internal static bool Active => !string.IsNullOrEmpty(Spec) || Demo.Active;

    internal static void Tick()
    {
        if (_done || string.IsNullOrEmpty(Spec) || Time.realtimeSinceStartup < _next) return;
        _next = Time.realtimeSinceStartup + 2f;
        try
        {
            var scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
            var mgr = UnityEngine.Object.FindObjectOfType<ConversationManager>();
            var displays = UnityEngine.Object.FindObjectOfType<ConversationDisplayManager>();
            var state = $"{scene} manager={mgr != null} displays={displays != null} loading={GameState.IsSceneLoading}";
            if (state != _scene) Plugin.Logger.LogInfo($"selftest: t={Time.realtimeSinceStartup:0} scene={_scene = state}");
            if (mgr == null || displays == null) return;
            var parts = Spec.Split(':');
            var id = new Il2CppSystem.Guid(parts[0]);
            var node = int.Parse(parts[1]);
            if (!_newGame)
            {
                if (!scene.Contains("MainMenu")) return;
                _newGame = true;
                // Part 1: decoding and audio output, without any game state.
                VoicePlayer.Instance.Enter(parts[2], node, false);
                // Part 2 needs a player character, so start a game (saving is blocked).
                UnityEngine.Object.FindObjectOfType<GameState>().NewGame(2, true);
                return;
            }
            if (scene.Contains("MainMenu") || GameState.IsSceneLoading) return;
            _done = true;
            var player = mgr.StartConversation(id, node, mgr.gameObject);
            Plugin.Logger.LogInfo($"selftest: started={player != null} node={player?.CurrentNodeID}");
        }
        catch (Exception e) { _done = true; Plugin.Logger.LogError(e); }
    }
}
