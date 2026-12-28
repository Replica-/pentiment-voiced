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
    internal static Plugin Instance;
    internal static ManualLogSource Logger;
    internal static ConfigEntry<float> Volume;
    internal static ConfigEntry<bool> VoicePlayer;
    internal static ConfigEntry<bool> SpeakOnHover;
    internal static ConfigEntry<bool> LogNodes;
    internal static string VoiceDir;

    public override void Load()
    {
        Instance = this;
        Logger = Log;
        Config.SaveOnConfigSet = false;  // dragging the slider would write the file at every step
        Volume = Config.Bind("Audio", "VoiceVolume", 0.8f,
            "Voice volume, 0 to 1. Also a slider on the game's sound options page");
        VoicePlayer = Config.Bind("Audio", "VoicePlayerLines", true, "Also speak your own replies");
        SpeakOnHover = Config.Bind("Audio", "SpeakRepliesOnHover", true,
            "Speak a reply while you point at it, instead of after you pick it");
        LogNodes = Config.Bind("Debug", "LogNodes", false, "Log every dialogue node and its expected file");
        var dir = Config.Bind("Audio", "VoiceFolder", "../voices/lines",
            "Folder with <conversation>/<node>.ogg, relative to the launch folder").Value;
        VoiceDir = Path.GetFullPath(Path.Combine(Paths.GameRootPath, dir));

        Config.Save();

        AddComponent<VoicePlayer>();
        LoaderFix.Apply();
        new Harmony("local.pentiment.voice").PatchAll(typeof(Hooks));
        // On its own, so that a change to the options screen can never silence the voices.
        try { new Harmony("local.pentiment.voice.options").PatchAll(typeof(VolumeSlider)); }
        catch (Exception e) { Log.LogError($"no volume slider: {e}"); }
        if (SelfTest.Active) LogNodes.Value = true;
        if (SelfTest.Active || OptionsTest.Active) new Harmony("local.pentiment.voice.test").PatchAll(typeof(NoSaves));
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

    /// <summary>A reply gains focus when the mouse points at it or the controller moves to it.</summary>
    [HarmonyPostfix]
    [HarmonyPatch(typeof(ConversationText), nameof(ConversationText.SetFocused))]
    private static void ReplyFocused(ConversationText __instance, bool isFocused)
    {
        try
        {
            var node = __instance.Node;
            if (node == null || node.GetIl2CppType().Name != "PlayerResponseNode") return;
            var conv = __instance.m_flowChart?.TryCast<Conversation>();
            if (conv != null) VoicePlayer.Instance?.Hover(conv.StringTableName, node.NodeID, isFocused, __instance.FocusTransform);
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
    private string _hovered;        // reply being pointed at, waiting to be spoken
    private float _hoverAt;
    private string _spokenReply;    // last reply spoken because it was pointed at
    private bool _listOpened;       // nothing highlighted yet since the last line
    private string _auto;           // reply highlighted by the game itself
    private RectTransform _autoArea;
    internal static Vector2? TestPointer;
    private const float HoverDelay = 0.15f;  // so sweeping the mouse across the list stays quiet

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
        if (_auto != null && PointerOver(_autoArea))
        {
            _hovered = File.Exists(_auto) ? _auto : null;
            _hoverAt = Time.unscaledTime;
            _auto = null;
        }
        // Whoever is speaking finishes first, except another reply being previewed.
        if (_hovered != null && Time.unscaledTime - _hoverAt >= HoverDelay && (!_source.isPlaying || _playingReply))
        {
            _spokenReply = _hovered;
            _hovered = null;
            _source.Stop();
            _playingReply = true;
            Play(_spokenReply);
        }
        if (_source.isPlaying) _source.volume = Loudness;  // follows both sliders while speaking
        if (_saveAt > 0f && Time.unscaledTime > _saveAt)
        {
            _saveAt = 0f;
            Plugin.Instance.Config.Save();
        }
        try { TitleNote.Tick(); }
        catch (Exception e) { Plugin.Logger.LogError(e); }
        SelfTest.Tick();
        Demo.Tick();
        OptionsTest.Tick();
    }

    private static bool PointerOver(RectTransform area)
    {
        var mouse = TestPointer ?? MousePosition();
        if (area == null || mouse == null) return false;
        var canvas = area.GetComponentInParent<Canvas>()?.rootCanvas;
        var camera = canvas == null || canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : canvas.worldCamera;
        return RectTransformUtility.RectangleContainsScreenPoint(area, mouse.Value, camera);
    }

    internal static Vector2? MousePosition() => UnityEngine.InputSystem.Mouse.current?.position?.ReadValue();

    private static string FileFor(string table, int node) =>
        Path.Combine(Plugin.VoiceDir, table.ToLowerInvariant().Replace('/', Path.DirectorySeparatorChar), node + ".ogg");

    internal void Hover(string table, int node, bool on, RectTransform area)
    {
        if (!Plugin.SpeakOnHover.Value || !Plugin.VoicePlayer.Value) return;
        var file = FileFor(table, node);
        if (Plugin.LogNodes.Value) Plugin.Logger.LogInfo($"hover {table}/{node} on={on}");
        if (!on)
        {
            if (_hovered == file) _hovered = null;
            if (_auto == file) _auto = null;
            return;
        }
        // The game highlights one reply by itself when a list opens. Only speak that one
        // once the mouse is really on it; any later change of highlight is the player's doing.
        if (_listOpened)
        {
            _listOpened = false;
            _auto = file;
            _autoArea = area;
            return;
        }
        _auto = null;
        if (_hovered == file || (_spokenReply == file && _playingReply && _source.isPlaying)) return;
        _hovered = File.Exists(file) ? file : null;
        _hoverAt = Time.unscaledTime;
    }

    internal void Enter(string table, int node, bool reply)
    {
        var file = FileFor(table, node);
        var exists = File.Exists(file) && (!reply || Plugin.VoicePlayer.Value);
        _hovered = _auto = null;
        _listOpened = true;
        Demo.NodeEntered(node);
        if (Plugin.LogNodes.Value) Plugin.Logger.LogInfo($"node {table}/{node} reply={reply} voiced={exists}");

        // Already spoken while it was pointed at: don't repeat it.
        if (reply && _spokenReply == file)
        {
            _spokenReply = null;
            return;
        }
        _spokenReply = null;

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

    internal void ConversationEnded() => _queued = _hovered = _spokenReply = null;

    internal bool IsPlaying => _source.isPlaying;

    /// <summary>The voices do not run through the game's mixer, so apply its master volume here.</summary>
    private static float Loudness =>
        Application.isBatchMode ? 0f : Mathf.Clamp01(Plugin.Volume.Value) * Mathf.Clamp01(GameOptions.MasterVolume);

    private float _saveAt;

    /// <summary>The slider moved: apply it at once, and say something so the player can hear the level.</summary>
    internal void VolumeChanged()
    {
        _source.volume = Loudness;
        _saveAt = Time.unscaledTime + 1f;
        var sample = Path.Combine(Plugin.VoiceDir, "conversations", "act1", "act1_wojslav_arrival", "64.ogg");
        if (!_source.isPlaying && File.Exists(sample)) Play(sample);
    }

    private void Play(string file)
    {
        try
        {
            var (samples, channels, rate) = Decode(file);
            if (_clip != null) Destroy(_clip);
            Amplify(samples, rate * channels);
            _clip = AudioClip.Create(Path.GetFileName(file), samples.Length / channels, channels, rate, false);
            _clip.SetData(samples, 0);
            _source.clip = _clip;
            _source.volume = Loudness;
            _source.Play();
            if (Plugin.LogNodes.Value)
                Plugin.Logger.LogInfo($"playing at={DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()} {file} length={_clip.length:0.00}s isPlaying={_source.isPlaying}");
        }
        catch (Exception e) { Plugin.Logger.LogError($"{file}: {e}"); }
    }

    /// <summary>
    /// Doubles the level, since the clips are made fairly quiet. Peaks that would go over the top are
    /// turned down smoothly around the moment they happen instead of being cut off, which would crackle.
    /// </summary>
    internal static void Amplify(float[] samples, int perSecond, float gain = 2f, float top = 0.97f)
    {
        var step = Math.Max(1, perSecond / 200);  // 5 ms
        var blocks = samples.Length / step + 2;
        var need = new float[blocks];
        for (var b = 0; b < blocks; b++)
        {
            var peak = 0f;
            for (var i = b * step; i < Math.Min(samples.Length, (b + 1) * step); i++) peak = Math.Max(peak, Math.Abs(samples[i]));
            need[b] = peak * gain > top ? top / peak : gain;
        }
        // Each block takes the lowest gain needed nearby, then the steps are smoothed out.
        const int near = 6;
        var low = new float[blocks];
        for (var b = 0; b < blocks; b++)
        {
            low[b] = gain;
            for (var k = Math.Max(0, b - near); k <= Math.Min(blocks - 1, b + near); k++) low[b] = Math.Min(low[b], need[k]);
        }
        var smooth = new float[blocks];
        for (var b = 0; b < blocks; b++)
        {
            var sum = 0f;
            for (var k = b - near + 1; k <= b + near - 1; k++) sum += low[Math.Clamp(k, 0, blocks - 1)];
            smooth[b] = sum / (2 * near - 1);
        }
        for (var i = 0; i < samples.Length; i++)
        {
            var b = i / step;
            var t = (i % step) / (float)step;
            samples[i] *= smooth[b] + (smooth[b + 1] - smooth[b]) * t;
        }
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
