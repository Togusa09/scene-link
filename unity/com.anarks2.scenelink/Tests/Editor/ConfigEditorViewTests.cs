using System.IO;
using Newtonsoft.Json.Linq;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;
using UnityEngine.UIElements;

namespace SceneLink.Editor.Tests
{
    /// <summary>Drives the config editor's controls in a real window, as a person would.</summary>
    public class ConfigEditorViewTests
    {
        sealed class Window : EditorWindow
        {
        }

        string tempFolder;
        string path;
        SceneLinkUnitySettings settings;
        Window window;
        ConfigEditorView view;

        [SetUp]
        public void SetUp()
        {
            tempFolder = Path.Combine(Path.GetTempPath(), "SceneLinkTests_" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempFolder);
            path = Path.Combine(tempFolder, SceneLinkConfigLoader.ConfigFileName);
            File.Copy(Fixtures.PathOf("space1.json"), path);
            settings = ScriptableObject.CreateInstance<SceneLinkUnitySettings>();
            settings.ConfigPath = path;
            window = ScriptableObject.CreateInstance<Window>();
            window.Show();
            view = AddView();
        }

        [TearDown]
        public void TearDown()
        {
            window.Close();
            Object.DestroyImmediate(settings);
            Session.Revert();
            ConfigEditSession.ForgetSessions();
            SceneLinkConfigLoader.ClearCache();
            Directory.Delete(tempFolder, true);
        }

        ConfigEditSession Session => ConfigEditSession.For(path);

        ConfigEditorView AddView()
        {
            var status = new ConfigStatusView();
            var added = new ConfigEditorView(status);
            window.rootVisualElement.Add(status);
            window.rootVisualElement.Add(added);
            status.Refresh(settings);
            added.Show(path);
            return added;
        }

        static T Find<T>(VisualElement root, string name) where T : VisualElement
        {
            var found = root.Q<T>(name);
            Assert.That(found, Is.Not.Null, $"no {typeof(T).Name} named '{name}'");
            return found;
        }

        void Open(params string[] foldouts)
        {
            foreach (string name in foldouts)
                Find<Foldout>(view, name).value = true;
        }

        void Click(string name)
        {
            var button = Find<Button>(view, name);
            Assert.That(button.enabledInHierarchy, Is.True, name + " is disabled");
            using (var submit = NavigationSubmitEvent.GetPooled())
            {
                submit.target = button;
                button.SendEvent(submit);
            }
        }

        [Test]
        public void FieldsAreBuiltWhenOpened()
        {
            Assert.That(view.Q<TextField>("$.project.name"), Is.Null);
            Open("config-editor", "$.project");
            Assert.That(Find<TextField>(view, "$.project.name").value, Is.EqualTo("Space1"));
            Assert.That(Session.IsDirty, Is.False, "showing the config changes nothing");
        }

        [Test]
        public void EditingAFieldAndSavingWritesTheFile()
        {
            Assert.That(Find<Button>(view, "config-save").enabledSelf, Is.False);
            Open("config-editor", "$.project");
            var field = Find<TextField>(view, "$.project.name");
            field.value = "From the inspector";
            Assert.That(view.Q<TextField>("$.project.name"), Is.SameAs(field), "typing keeps the field, and so its focus");
            Assert.That(Find<Button>(view, "config-reimport").enabledSelf, Is.False);

            Click("config-save");
            Assert.That(SceneLinkConfigLoader.Load(path).ProjectName, Is.EqualTo("From the inspector"));
            Assert.That(Find<Button>(view, "config-save").enabledSelf, Is.False);
            Assert.That(Find<Button>(view, "config-reimport").enabledSelf, Is.True);
        }

        [Test]
        public void AnErrorShowsBesideItsFieldAndBlocksSaving()
        {
            Open("config-editor", "$.assetTypes", "$.assetTypes.SPACECRAFT");
            const string name = "$.assetTypes.SPACECRAFT.pathTemplate";
            var error = Find<Label>(view, name + ":error");
            Assert.That(error.style.display.value, Is.EqualTo(DisplayStyle.None));

            Find<TextField>(view, name).value = "Assets/{ship}";
            Assert.That(error.style.display.value, Is.EqualTo(DisplayStyle.Flex));
            StringAssert.Contains("{ship}", error.text);
            Assert.That(Find<Button>(view, "config-save").enabledSelf, Is.False);

            Click("config-revert");
            Assert.That(Find<TextField>(view, name).value, Does.StartWith("Assets/_Game/Spacecraft/"));
            Assert.That(Session.IsDirty, Is.False);
        }

        [Test]
        public void OptionalValuesStayOutOfTheFileUntilSet()
        {
            Session.Set(Session.Document, ConfigSchema.Root, "conventions", new JObject());
            Open("config-editor", "$.conventions");
            var conventions = (JObject)Session.Document["conventions"];
            var prefix = Find<TextField>(view, "$.conventions.prefabMarkerPrefix");
            Assert.That(prefix.textEdition.placeholder, Is.EqualTo("Prefab_"));
            prefix.value = "Place_";
            Assert.That((string)conventions["prefabMarkerPrefix"], Is.EqualTo("Place_"));
            prefix.value = "";
            Assert.That(conventions.ContainsKey("prefabMarkerPrefix"), Is.False);

            var axis = Find<DropdownField>(view, "$.conventions.upAxis");
            Assert.That(axis.value, Is.EqualTo("Default (Z)"));
            axis.value = "Y";
            Assert.That((string)conventions["upAxis"], Is.EqualTo("Y"));
            axis.value = "Default (Z)";
            Assert.That(conventions.ContainsKey("upAxis"), Is.False);
        }

        [Test]
        public void TogglesInsideAFoldoutDoNotCloseIt()
        {
            Open("config-editor", "$.assetTypes", "$.assetTypes.SPACECRAFT");
            var toggle = Find<Toggle>(view, "$.assetTypes.SPACECRAFT.requiresPartKind");
            toggle.value = !toggle.value;
            Assert.That((bool)Session.Document["assetTypes"]["SPACECRAFT"]["requiresPartKind"], Is.EqualTo(toggle.value));
            Assert.That(Session.Expanded, Does.Contain("$.assetTypes.SPACECRAFT"));
            Assert.That(Find<Foldout>(view, "$.assetTypes.SPACECRAFT").value, Is.True);
        }

        [Test]
        public void EntriesAreAddedOpenAndRenamedInPlace()
        {
            Open("config-editor", "$.assetTypes");
            Click("$.assetTypes:new");
            Assert.That(Find<Foldout>(view, "$.assetTypes.NEW").value, Is.True);
            Find<TextField>(view, "$.assetTypes.NEW:key").value = "PROP";
            Assert.That(Find<Foldout>(view, "$.assetTypes.PROP").value, Is.True, "stays open under its new key");
            Find<TextField>(view, "$.assetTypes.PROP.pathTemplate").value = "Assets/Props";
            Assert.That(Session.Errors, Is.Empty);

            Click("$.assetTypes.PROP:remove");
            Assert.That(view.Q<Foldout>("$.assetTypes.PROP"), Is.Null);
            Assert.That(Session.IsDirty, Is.False);
        }

        [Test]
        public void EveryViewOfAFileShowsTheSameEdits()
        {
            Open("config-editor", "$.project");
            var other = AddView();
            Find<TextField>(view, "$.project.name").value = "Shared";
            Assert.That(Find<TextField>(other, "$.project.name").value, Is.EqualTo("Shared"));
        }

        [Test]
        public void NumbersAreTypedAndVectorsKeepThreeItems()
        {
            const string pins = "$.assetTypes.SPLICING_CONNECTOR.sceneTemplate.pins";
            const string marker = "$.assetTypes.SPLICING_CONNECTOR.sceneTemplate.objects[0]";
            Open("config-editor", "$.assetTypes", "$.assetTypes.SPLICING_CONNECTOR", "$.assetTypes.SPLICING_CONNECTOR.sceneTemplate", pins);
            var json = Session.Document["assetTypes"]["SPLICING_CONNECTOR"]["sceneTemplate"];

            Find<TextField>(view, pins + ".radius").value = "0.25";
            Find<TextField>(view, pins + ".defaultCount").value = "6";
            Assert.That((double)json["pins"]["radius"], Is.EqualTo(0.25));
            Assert.That(json["pins"]["defaultCount"].Type, Is.EqualTo(JTokenType.Integer));
            Assert.That(Session.Errors, Is.Empty);
            Find<TextField>(view, pins + ".defaultCount").value = "six";
            Assert.That(Session.Errors.Count, Is.EqualTo(1));
            Find<TextField>(view, pins + ".defaultCount").value = "";
            Assert.That(json["pins"]["defaultCount"], Is.Null);

            Open("$.assetTypes.SPLICING_CONNECTOR.sceneTemplate.objects", marker);
            Click(marker + ".offset:add");
            Assert.That(((JArray)json["objects"][0]["offset"]).Count, Is.EqualTo(3));
            Assert.That(Session.Errors, Is.Empty);
            Assert.That(view.Q<Button>(marker + ".offset:new"), Is.Null);
            Assert.That(view.Q<Button>(marker + ".offset[0]:remove"), Is.Null);
        }

        [Test]
        public void EveryFixtureCanBeShownInFull()
        {
            foreach (string file in Directory.GetFiles(Fixtures.ConfigFolder, "*.json"))
            {
                if (!(SceneLinkConfigLoader.ParseJson(File.ReadAllText(file), file) is JObject))
                    continue;
                File.Copy(file, path, true);
                view.Show(path);
                string before = ConfigEditSession.ToJson(Session.Document);
                if (before.Length > 100000)
                    continue; // validation-cases.json is a table of edits, not a config.
                Find<Foldout>(view, "config-editor").value = true;
                for (int depth = 0; depth < 12; depth++)
                    view.Query<Foldout>().ToList().ForEach(foldout => foldout.value = true);
                Assert.That(ConfigEditSession.ToJson(Session.Document), Is.EqualTo(before), file);
            }
        }

        [Test]
        public void TheInspectorHoldsTheEditor()
        {
            var editor = UnityEditor.Editor.CreateEditor(settings);
            try
            {
                var inspector = editor.CreateInspectorGUI();
                Assert.That(inspector.Q<ConfigEditorView>(), Is.Not.Null);
            }
            finally
            {
                Object.DestroyImmediate(editor);
            }
        }
    }
}
