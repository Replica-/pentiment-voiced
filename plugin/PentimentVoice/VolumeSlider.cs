using System;
using System.IO;
using System.Linq;
using Game.UI;
using HarmonyLib;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace PentimentVoice;

/// <summary>A "Voice Volume" slider under the game's own ones on the sound page of the options.</summary>
internal static class VolumeSlider
{
    private const string RowName = "PentimentVoiceVolume";

    [HarmonyPostfix]
    [HarmonyPatch(typeof(OptionsViewAudio), nameof(OptionsViewAudio.Show))]
    private static void Shown(OptionsViewAudio __instance)
    {
        try { Add(__instance); }
        catch (Exception e) { Plugin.Logger.LogError(e); }
    }

    /// <summary>The copied row would otherwise explain the writing volume at the bottom of the page.</summary>
    [HarmonyPostfix]
    [HarmonyPatch(typeof(OptionsWidget), nameof(OptionsWidget.SetFocused))]
    private static void Focused(OptionsWidget __instance, bool isFocused)
    {
        try
        {
            if (isFocused && __instance.name == RowName) OptionDescription.SetText("Adjusts the volume of the spoken voices");
        }
        catch (Exception e) { Plugin.Logger.LogError(e); }
    }

    private static void Add(OptionsViewAudio view)
    {
        var model = RowOf(view.SliderWritingVolume, view.SliderAmbientSoundsVolume);
        var row = model.parent.Find(RowName);
        if (row == null)
        {
            row = UnityEngine.Object.Instantiate(model.gameObject, model.parent).transform;
            row.name = RowName;
            row.SetSiblingIndex(model.GetSiblingIndex() + 1);
            // The game arranges the page once and then switches the layout off.
            var layout = model.parent.GetComponent<LayoutGroup>();
            if (layout == null || !layout.enabled)
            {
                // Placed by hand: keep the distance the game's own last two rows have.
                var last = model.Cast<RectTransform>();
                var before = RowOf(view.SliderMusicVolume, view.SliderWritingVolume).Cast<RectTransform>();
                row.Cast<RectTransform>().anchoredPosition = last.anchoredPosition + (last.anchoredPosition - before.anchoredPosition);
            }
            var slider = row.GetComponentInChildren<Slider>(true);
            // A fresh event drops the copied link to the game's writing volume.
            slider.onValueChanged = new Slider.SliderEvent();
            slider.onValueChanged.AddListener((UnityEngine.Events.UnityAction<float>)(v => Changed(slider, v)));
            // Lets the pointing hand, a controller and the arrow keys reach the row.
            view.AudioFocusGroup.AddTarget(slider);
            view.AudioFocusGroup.RefreshTargetsAndRebuildNav();
        }
        var mine = row.GetComponentInChildren<Slider>(true);
        mine.SetValueWithoutNotify(Mathf.Lerp(mine.minValue, mine.maxValue, Mathf.Clamp01(Plugin.Volume.Value)));
        Relabel(row, mine);
    }

    /// <summary>The largest parent of a slider that holds no other slider: its whole row, with the label.</summary>
    private static Transform RowOf(Slider slider, Slider other)
    {
        var row = slider.transform;
        while (row.parent != null && !other.transform.IsChildOf(row.parent)) row = row.parent;
        return row;
    }

    /// <summary>Anything on the label that would put the game's own text back is switched off.</summary>
    private static void Relabel(Transform row, Slider slider)
    {
        var widget = row.GetComponentInChildren<OptionsWidget>(true);
        var label = widget?.m_optionLabel ?? row.GetComponentsInChildren<TextMeshProUGUI>(true).FirstOrDefault(t => !t.transform.IsChildOf(slider.transform));
        if (label == null) return;
        foreach (var c in label.GetComponents<MonoBehaviour>())
            if (c.GetIl2CppType().Name.Contains("Label") || c.GetIl2CppType().Name.Contains("Locali")) c.enabled = false;
        label.text = "Voice Volume";
    }

    private static void Changed(Slider slider, float value)
    {
        Plugin.Volume.Value = Mathf.InverseLerp(slider.minValue, slider.maxValue, value);
        VoicePlayer.Instance?.VolumeChanged();
    }
}

/// <summary>A small note above the version number on the title screen, so it is clear the voices are on.</summary>
internal static class TitleNote
{
    private static float _next;
    private static GameObject _note;

    internal static void Tick()
    {
        if (Time.unscaledTime < _next) return;
        _next = Time.unscaledTime + 1f;
        if (_note != null || !UnityEngine.SceneManagement.SceneManager.GetActiveScene().name.Contains("MainMenu")) return;
        var version = UnityEngine.Object.FindObjectOfType<MainMenuManager>()?.MainMenuBuildNum;
        if (version == null) return;
        _note = UnityEngine.Object.Instantiate(version.gameObject, version.transform.parent);
        _note.name = "PentimentVoiceNote";
        var text = _note.GetComponent<TextMeshProUGUI>();
        // Whatever fills in the version number must not do so here.
        foreach (var c in _note.GetComponents<MonoBehaviour>())
            if (c.Pointer != text.Pointer) c.enabled = false;
        text.enableWordWrapping = false;
        text.overflowMode = TextOverflowModes.Overflow;
        text.text = "Voices mod activated";
        var at = _note.GetComponent<RectTransform>();
        at.anchoredPosition += new Vector2(0f, version.fontSize * 1.4f);
        if (OptionsTest.Active) Plugin.Logger.LogInfo($"options title note at {at.anchoredPosition}, version \"{version.text}\" at {version.rectTransform.anchoredPosition}, size {version.fontSize}, {version.alignment}");
    }
}

/// <summary>PENTIMENT_VOICE_OPTIONS=folder: opens the sound page, describes it, moves the slider and takes pictures.</summary>
internal static class OptionsTest
{
    private static readonly string Folder = Environment.GetEnvironmentVariable("PENTIMENT_VOICE_OPTIONS");
    internal static bool Active => !string.IsNullOrEmpty(Folder);
    private static int _step;
    private static float _next = 14f;

    internal static void Tick()
    {
        if (!Active || _step > 6 || Time.realtimeSinceStartup < _next) return;
        _next = Time.realtimeSinceStartup + 2f;
        try { Advance(); }
        catch (Exception e) { _step = 9; Plugin.Logger.LogError(e); Say("finished"); }
    }

    private static void Say(string what) => Plugin.Logger.LogInfo("options " + what);

    private static void Advance()
    {
        Application.runInBackground = true;
        var windows = Resources.FindObjectsOfTypeAll(Il2CppInterop.Runtime.Il2CppType.Of<OptionsWindow>());
        if (windows.Length == 0 || !UnityEngine.SceneManagement.SceneManager.GetActiveScene().name.Contains("MainMenu")) return;
        var window = windows[0].Cast<OptionsWindow>();
        var view = window.GetComponentInChildren<OptionsViewAudio>(true);
        var row = view.SliderWritingVolume.transform;
        switch (_step++)
        {
            case 0:
                Shot("options_title");
                break;
            case 1:
                window.ShowWindow();
                break;
            case 2:
                for (var i = 0; i < window.Tabs.Length; i++)
                {
                    var at = window.Tabs[i].TryCast<Component>();
                    Say($"tab {i} {at?.name} {window.Tabs[i].GetIl2CppType().Name}");
                }
                Say($"views {string.Join(", ", window.GetComponentsInChildren<OptionsViewBase>(true).Select(v => v.name + " " + v.GetIl2CppType().Name))}");
                for (var i = 0; i < window.Tabs.Length && !view.gameObject.activeInHierarchy; i++) window.GoToTab(i, true);
                if (!view.gameObject.activeInHierarchy) view.Show();
                break;
            case 3:
                Say($"page shown {view.gameObject.activeInHierarchy}; listener volume {AudioListener.volume}, master slider {view.SliderMaster.value} of {view.SliderMaster.minValue}..{view.SliderMaster.maxValue}, nav {view.SliderWritingVolume.navigation.mode}");
                var master = view.SliderMaster.value;
                view.SliderMaster.value = 0.5f;
                Say($"master at half: game option {Game.GameOptions.MasterVolume}, listener {AudioListener.volume}");
                view.SliderMaster.value = master;
                Say($"master put back: {Game.GameOptions.MasterVolume}");
                if (Application.isBatchMode) Describe(view.transform, 0);
                Shot("options_1");
                break;
            case 4:
                var mine = view.GetComponentsInChildren<Slider>(true).First(s => RowIsMine(s.transform));
                var writing = view.SliderWritingVolume.value;
                mine.value = Mathf.Lerp(mine.minValue, mine.maxValue, 0.3f);
                view.SliderWritingVolume.navigation.selectOnDown?.Select();
                Say($"up from the voice row: {mine.navigation.selectOnUp?.transform.parent.name}; down from writing is it: {view.SliderWritingVolume.navigation.selectOnDown?.Pointer == mine.Pointer}");
                Say($"slider moved to 30%: saved volume {Plugin.Volume.Value:0.00}, playing {VoicePlayer.Instance.IsPlaying}, writing slider unchanged {writing == view.SliderWritingVolume.value}");
                break;
            case 5:
                var chosen = UnityEngine.EventSystems.EventSystem.current.currentSelectedGameObject;
                Say($"the voice row stays selected: {chosen != null && RowIsMine(chosen.transform)}");
                Shot("options_2");
                break;
            case 6:
                Say("finished");
                break;
        }
    }

    private static bool RowIsMine(Transform t)
    {
        for (; t != null; t = t.parent) if (t.name == "PentimentVoiceVolume") return true;
        return false;
    }

    private static void Shot(string name) => ScreenCapture.CaptureScreenshot(Path.Combine(Folder, name + ".png"));

    private static void Describe(Transform t, int depth)
    {
        if (depth > 6) return;
        var r = t.TryCast<RectTransform>();
        var text = t.GetComponent<TextMeshProUGUI>()?.text;
        Say($"{new string(' ', depth * 2)}{t.name} on={t.gameObject.activeSelf} at={r?.anchoredPosition} size={r?.rect.size} "
            + string.Join(",", t.GetComponents<Component>().Select(c => c.GetIl2CppType().Name)) + (text == null ? "" : $" \"{text}\""));
        for (var i = 0; i < t.childCount; i++) Describe(t.GetChild(i), depth + 1);
    }
}
