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
/// PENTIMENT_VOICE_DEMO=mapGuid|conversationGuid|startNode|preferred reply nodes (comma separated)|output folder|day,hour
/// </summary>
internal static class Demo
{
    private static readonly string Spec = Environment.GetEnvironmentVariable("PENTIMENT_VOICE_DEMO");
    internal static bool Active => !string.IsNullOrEmpty(Spec);

    private enum Step { Menu, FirstScene, Leave, Travel, Settle, Talk, Done }
    private static Step _step;
    private static float _next = 5f, _nodeAt;
    private static int _shots;
    private static bool _shotTaken;
    private static string _node = "start";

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
                Say("everyone: " + string.Join(", ", Resources.FindObjectsOfTypeAll(Il2CppInterop.Runtime.Il2CppType.Of<Character>())
                    .Select(o => o.Cast<Character>()).Where(c => c.gameObject.scene.IsValid())
                    .Select(c => $"{c.gameObject.name}@{c.gameObject.scene.name}{(c.gameObject.activeInHierarchy ? "" : "(hidden)")}{c.transform.position}")));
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
            _shotTaken = true;
            ScreenCapture.CaptureScreenshot(Path.Combine(spec[4], $"{++_shots:00}_node{_node}.png"));
            return;
        }
        var bubble = display.ActiveBubble;
        var nodes = bubble?.m_nodesToRender;
        if (nodes != null && nodes.Count > 0 && nodes[0].GetIl2CppType().Name == "PlayerResponseNode"
            && nodes[0].NodeID.ToString() != _node)
        {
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
