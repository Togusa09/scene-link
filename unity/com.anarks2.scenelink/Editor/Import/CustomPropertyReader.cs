using System;
using System.Collections.Generic;

namespace SceneLink.Editor
{
    /// <summary>
    /// Picks the SceneLink custom properties (<c>customProperties</c> in the config) out of an object's
    /// FBX user properties. A property is written as the config's property prefix plus its key
    /// (<c>scenelink_collision_domain</c>); keys with a legacy prefix (<c>space1_collision_domain</c>)
    /// are read too. Names are compared ignoring case. When both forms are present, the current prefix wins.
    /// </summary>
    public sealed class CustomPropertyReader
    {
        readonly Dictionary<string, string> currentKeys = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        readonly Dictionary<string, string> legacyKeys = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);

        public CustomPropertyReader(SceneLinkConfig config)
        {
            if (config == null)
                throw new ArgumentNullException(nameof(config));
            foreach (var property in config.CustomProperties)
            {
                currentKeys[config.PropertyPrefix + property.Key] = property.Key;
                foreach (string legacy in config.LegacyPrefixes)
                {
                    if (!string.IsNullOrEmpty(legacy))
                        legacyKeys[legacy + property.Key] = property.Key;
                }
            }
        }

        /// <summary>The SceneLink properties among the names and values, by config key, with values as written.</summary>
        public IReadOnlyDictionary<string, object> Read(IReadOnlyList<string> propertyNames, IReadOnlyList<object> values)
        {
            var result = new Dictionary<string, object>(StringComparer.Ordinal);
            if (propertyNames == null || values == null)
                return result;

            int count = Math.Min(propertyNames.Count, values.Count);
            for (int i = 0; i < count; i++)
            {
                string name = propertyNames[i] ?? string.Empty;
                if (legacyKeys.TryGetValue(name, out string legacyKey) && !result.ContainsKey(legacyKey))
                    result[legacyKey] = values[i];
            }
            for (int i = 0; i < count; i++)
            {
                string name = propertyNames[i] ?? string.Empty;
                if (currentKeys.TryGetValue(name, out string key))
                    result[key] = values[i];
            }
            return result;
        }
    }
}
