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
/// PENTIMENT_VOICE_DEMO=mapGuid|conversationGuid|startNode|preferred reply nodes (comma separated)|output folder|day,hour|character name
/// </summary>
internal static class Demo
{
    private static readonly string Spec = Environment.GetEnvironmentVariable("PENTIMENT_VOICE_DEMO");
    internal static bool Active => !string.IsNullOrEmpty(Spec);

    private enum Step { Menu, FirstScene, Leave, Travel, Settle, Start, Talk, Done }
    private static Step _step;
    private static float _next = 5f, _nodeAt;
    private static int _shots;
    private static bool _shotTaken;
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
                Say("new game");
                state.NewGame(2, true);
                _step = Step.FirstScene;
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
            if (!c.gameObject.scene.IsValid() || !c.gameObject.name.EndsWith("_" + name)) continue;
            for (var t = c.transform; t != null; t = t.parent)
            {
                Say($"wake {t.name} active={t.gameObject.activeSelf} at {t.position}");
                if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
            }
        }
    }

    private static void Talk(string[] spec)
    {
        if (VoicePlayer.Instance.IsPlaying) return;
        if (Plugin.LogNodes.Value) Say($"tick node={_node} age={Time.realtimeSinceStartup - _nodeAt:0.0}");
        var display = UnityEngine.Object.FindObjectOfType<ConversationDisplayManager>().GetCurrentInteractiveDisplay();
        if (display == null || display.FlowChartPlayer == null || display.FlowChartPlayer.Completed
            || Time.realtimeSinceStartup - _nodeAt > 40f)
        {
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
            Say($"choices: {nodes.Count}, picking node {nodes[pick].NodeID}");
            ScreenCapture.CaptureScreenshot(Path.Combine(spec[4], $"{++_shots:00}_choices.png"));
            bubble.QuickPickResponse(pick);
        }
        else display.OnConversationContinueInput();
        _next = Time.realtimeSinceStartup + 1f;
    }
}
