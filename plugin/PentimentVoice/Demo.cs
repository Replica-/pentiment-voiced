using System;
using System.IO;
using System.Linq;
using Game;
using Game.GameData;
using Game.UI;
using UnityEngine;

namespace PentimentVoice;

/// <summary>
/// Unattended walk through one conversation, for screenshots and recordings.
/// PENTIMENT_VOICE_DEMO=mapGuid|conversationGuid|startNode|preferred reply nodes (comma separated)|output folder|day,hour|character names (comma separated)
/// With "opening" as the map it plays the dream that opens a new game instead.
/// </summary>
internal static class Demo
{
    private static readonly string Spec = Environment.GetEnvironmentVariable("PENTIMENT_VOICE_DEMO");
    internal static bool Active => !string.IsNullOrEmpty(Spec);

    private enum Step { Menu, FirstScene, Leave, Travel, Settle, Start, Opening, Talk, Done }
    private static bool Opening => Spec.StartsWith("opening|");
    private static Step _step;
    private static float _next = 5f, _nodeAt;
    private static int _shots;
    private static bool _shotTaken, _arrived, _pointing;
    private static int _hoverStep;
    private static string _node = "start", _choicesFor;

    internal static void NodeEntered(int node)
    {
        if (!Active) return;
        _node = node.ToString();
        _nodeAt = Time.realtimeSinceStartup;
        _next = _nodeAt + 1.5f;
        _shotTaken = false;
    }

    private static void Say(string what) =>
        Plugin.Logger.LogInfo($"demo {DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()} {what}");

    internal static void Tick()
    {
        if (!Active || _step == Step.Done || Time.realtimeSinceStartup < _next) return;
        _next = Time.realtimeSinceStartup + 0.5f;
        try { Advance(Spec.Split('|')); }
        catch (Exception e) { _step = Step.Done; Plugin.Logger.LogError(e); Say("finished"); }
    }

    private static void Advance(string[] spec)
    {
        var scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
        switch (_step)
        {
            case Step.Menu:
                var state = UnityEngine.Object.FindObjectOfType<GameState>();
                if (!scene.Contains("MainMenu") || state == null) return;
                Application.runInBackground = true;
                // Windowless runs otherwise reach thousands of frames a second.
                if (Application.isBatchMode) { QualitySettings.vSyncCount = 0; Application.targetFrameRate = 60; }
                Say("new game");
                VoicePlayer.TestPointer = new Vector2(-1f, -1f);
                state.NewGame(2, true);  // true skips the parchment-scraping minigame, which needs a player
                _step = Opening ? Step.Opening : Step.FirstScene;
                _nodeAt = Time.realtimeSinceStartup;
                break;
            case Step.FirstScene:
                if (scene.Contains("MainMenu") || GameState.IsSceneLoading || GameState.PlayerCharacter == null) return;
                // Characters follow a schedule, so set the story clock first.
                var clock = spec[5].Split(',');
                Scripts.SetTimeToDayAndHour(int.Parse(clock[0]), int.Parse(clock[1]), true);
                _step = Step.Leave;
                _next += 6f;
                break;
            case Step.Leave:
                var map = ObsidianDataManager.GetGameDataObject(new Il2CppSystem.Guid(spec[0]))?.TryCast<MapGameData>();
                Say($"in {scene}, travelling to {map?.SceneName}");
                GameState.ChangeLevelWithTransition(map, null, SceneTransitionType.Black);
                _step = Step.Travel;
                _next += 2f;
                break;
            case Step.Travel:
                if (GameState.IsSceneLoading || GameState.PlayerCharacter == null || scene.Contains("guestroom")) return;
                Say($"arrived in {scene}; people: " + string.Join(", ",
                    UnityEngine.Object.FindObjectsOfType<Character>().Select(c => c.gameObject.name)));
                _step = Step.Settle;
                _next += 3f;
                break;
            case Step.Settle:
                HideDream();
                Wake(spec[6]);
                _step = Step.Start;
                _next += 3f;
                break;
            case Step.Start:
                Say("conversation start");
                _step = Step.Talk;
                var mgr = UnityEngine.Object.FindObjectOfType<ConversationManager>();
                mgr.StartConversation(new Il2CppSystem.Guid(spec[1]), int.Parse(spec[2]), GameState.PlayerCharacter.gameObject);
                break;
            case Step.Opening:
                // The dream's cutscene pauses at once and lets the player walk around, so start the talk ourselves.
                var dream = UnityEngine.Object.FindObjectsOfType<Cutscene>().FirstOrDefault(c => c.m_cutscenePlayBegan);
                if (GameState.IsSceneLoading || dream == null) return;
                if (!_arrived)
                {
                    _arrived = true;
                    _next += 6f;
                    Say($"arrived in {dream.name}; player {dream.m_playableCharacter?.name}, main {GameState.PlayerCharacter?.name}");
                    return;
                }
                Say("conversation start");
                _nodeAt = Time.realtimeSinceStartup;
                _step = Step.Talk;
                UnityEngine.Object.FindObjectOfType<ConversationManager>().StartConversation(
                    new Il2CppSystem.Guid(spec[1]), int.Parse(spec[2]), dream.m_playableCharacter ?? GameState.PlayerCharacter.gameObject);
                _next += 2f;
                break;
            case Step.Talk:
                Talk(spec);
                break;
        }
    }

    /// <summary>Skipping the intro leaves its dream courtyard loaded behind every later scene.</summary>
    private static void HideDream()
    {
        var player = GameState.PlayerCharacter.transform;
        foreach (var c in UnityEngine.Object.FindObjectsOfType<Character>())
        {
            if (!c.gameObject.name.Contains("PresterJohn")) continue;
            Transform top = null;
            for (var t = c.transform; t != null; t = t.parent)
            {
                var kids = string.Join(", ", Enumerable.Range(0, Math.Min(t.childCount, 14)).Select(k => t.GetChild(k).name));
                Say($"dream chain {t.name} player={player.IsChildOf(t)}: {kids}");
                if (!player.IsChildOf(t)) top = t;
            }
            Say($"dream hidden: {top?.name}");
            top?.gameObject.SetActive(false);
        }
        // The cutscene also hid the player.
        for (var t = player; t != null; t = t.parent)
        {
            Say($"player {t.name} active={t.gameObject.activeSelf} at {t.position}");
            if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
        }
        foreach (var r in player.GetComponentsInChildren<Renderer>(true))
        {
            Say($"player renderer {r.name} enabled={r.enabled} active={r.gameObject.activeInHierarchy} layer={r.gameObject.layer}");
            r.enabled = true;
            for (var t = r.transform; t != player; t = t.parent) if (t.name.Contains("Skeleton")) t.gameObject.SetActive(true);
        }
    }

    /// <summary>A scene reached without its usual doorway leaves the act's cast switched off.</summary>
    private static void Wake(string name)
    {
        foreach (var o in Resources.FindObjectsOfTypeAll(Il2CppInterop.Runtime.Il2CppType.Of<Character>()))
        {
            var c = o.Cast<Character>();
            if (!c.gameObject.scene.IsValid() || !name.Split(',').Any(n => c.gameObject.name.EndsWith("_" + n))) continue;
            for (var t = c.transform; t != null; t = t.parent)
            {
                Say($"wake {t.name} active={t.gameObject.activeSelf} at {t.position}");
                if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
            }
        }
    }

    /// <summary>With PENTIMENT_VOICE_CLICK=1 the walk clicks the first underlined name it meets, waits, then stops.</summary>
    private static readonly bool Clicks = Environment.GetEnvironmentVariable("PENTIMENT_VOICE_CLICK") == "1";
    private static bool _clicked;

    private static bool ClickNames(string[] spec)
    {
        if (_clicked)
        {
            ScreenCapture.CaptureScreenshot(Path.Combine(spec[4], "clicked.png"));
            Say("still running after the click, finished");
            _step = Step.Done;
            return true;
        }
        var links = UnityEngine.Object.FindObjectsOfType<BubbleTextLink>();
        if (links.Length == 0) return false;
        Say($"clicking \"{links[0].DisplayString}\" at node {_node}, one of {links.Length}");
        _clicked = true;
        _next = Time.realtimeSinceStartup + 6f;
        links[0].HandleTermClicked();
        Say("click returned");
        return true;
    }

    private static void Talk(string[] spec)
    {
        if (Clicks && ClickNames(spec)) return;
        if (VoicePlayer.Instance.IsPlaying && !_pointing) return;
        _pointing = false;
        if (Plugin.LogNodes.Value) Say($"tick node={_node} age={Time.realtimeSinceStartup - _nodeAt:0.0}");
        var display = UnityEngine.Object.FindObjectOfType<ConversationDisplayManager>().GetCurrentInteractiveDisplay();
        // The game runs the dream again after our copy ends, so stop at its last line.
        if (Opening && _node == "80") { Say("finished"); _step = Step.Done; return; }
        if (display == null || display.FlowChartPlayer == null || display.FlowChartPlayer.Completed
            || Time.realtimeSinceStartup - _nodeAt > 40f)
        {
            // Cutscenes leave gaps between lines.
            if (Opening && Time.realtimeSinceStartup - _nodeAt < 15f) return;
            Say("finished");
            _step = Step.Done;
            return;
        }
        if (!_shotTaken)
        {
            // Let the handwriting finish, or give up waiting after a while.
            if (display.ActiveBubble != null && !display.ActiveBubble.IsBlockingAnimationFinished
                && Time.realtimeSinceStartup - _nodeAt < 12f) return;
            _shotTaken = true;
            ScreenCapture.CaptureScreenshot(Path.Combine(spec[4], $"{++_shots:00}_node{_node}.png"));
            return;
        }
        var bubble = display.ActiveBubble;
        var nodes = bubble?.m_nodesToRender;
        if (nodes != null && nodes.Count > 0 && nodes[0].GetIl2CppType().Name == "PlayerResponseNode"
            && nodes[0].NodeID.ToString() != _node)
        {
            if (_choicesFor != _node)
            {
                _choicesFor = _node;
                _next = Time.realtimeSinceStartup + 4f;
                return;
            }
            var wanted = spec[3].Split(',');
            var pick = 0;
            for (var i = 0; i < nodes.Count; i++)
                if (wanted.Contains(nodes[i].NodeID.ToString())) pick = i;
            // Point at a different reply first, then at the wanted one, the way a mouse would.
            var texts = bubble.AllTexts;
            if (_hoverStep < 3)
            {
                if (_hoverStep == 0)
                {
                    // The game has highlighted the first reply: move the pretend mouse onto it.
                    _hoverStep++;
                    var area = texts[0].FocusTransform;
                    var canvas = area.GetComponentInParent<Canvas>().rootCanvas;
                    var camera = canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : canvas.worldCamera;
                    var middle = RectTransformUtility.WorldToScreenPoint(camera, area.TransformPoint(area.rect.center));
                    Say($"mouse {VoicePlayer.MousePosition()?.ToString() ?? "none"} -> {middle.x:0},{middle.y:0} of {Screen.width}x{Screen.height}, reply {nodes[0].NodeID}");
                    VoicePlayer.TestPointer = middle;
                    _next = Time.realtimeSinceStartup + 1.2f;
                    _pointing = true;
                    return;
                }
                var at = _hoverStep++ == 1 && nodes.Count > 1 ? (pick + 1) % nodes.Count : pick;
                Say($"pointing at node {nodes[at].NodeID}");
                for (var i = 0; i < texts.Count; i++) if (i != at) texts[i].SetFocused(false);
                texts[at].SetFocused(true);
                _next = Time.realtimeSinceStartup + (at == pick ? 0.6f : 1.2f);
                _pointing = at != pick;
                return;
            }
            _hoverStep = 0;
            VoicePlayer.TestPointer = new Vector2(-1f, -1f);
            Say($"choices: {nodes.Count}, picking node {nodes[pick].NodeID}");
            ScreenCapture.CaptureScreenshot(Path.Combine(spec[4], $"{++_shots:00}_choices.png"));
            bubble.QuickPickResponse(pick);
        }
        else display.OnConversationContinueInput();
        _next = Time.realtimeSinceStartup + 1f;
    }
}
