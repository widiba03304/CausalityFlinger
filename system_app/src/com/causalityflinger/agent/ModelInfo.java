package com.causalityflinger.agent;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

public final class ModelInfo {
    private static final Pattern ID = Pattern.compile("[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._:/-]*");
    public final String id;
    public final String name;
    public final boolean supportsImages;
    public final boolean capabilitiesKnown;
    public final int contextLength;

    public ModelInfo(String id, String name, boolean images, boolean known, int context) {
        this.id = id; this.name = name; supportsImages = images;
        capabilitiesKnown = known; contextLength = context;
    }
    public static boolean validId(String id) {
        return id != null && id.length() <= 256 && ID.matcher(id).matches();
    }
    static boolean contains(JSONArray values, String needle) {
        if (values != null) for (int i = 0; i < values.length(); i++) {
            if (needle.equals(values.optString(i))) return true;
        }
        return false;
    }
    public static List<ModelInfo> parseCatalog(String json) throws JSONException {
        JSONArray data = new JSONObject(json).getJSONArray("data");
        List<ModelInfo> models = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < data.length() && i < 10000; i++) {
            JSONObject row = data.optJSONObject(i);
            if (row == null) continue;
            String id = row.optString("id", "");
            if (!validId(id) || !seen.add(id)) continue;
            JSONObject architecture = row.optJSONObject("architecture");
            JSONArray output = architecture == null ? null : architecture.optJSONArray("output_modalities");
            if (output != null && !contains(output, "text")) continue;
            JSONArray input = architecture == null ? null : architecture.optJSONArray("input_modalities");
            String name = row.optString("name", id);
            if (name.isEmpty() || name.length() > 256) name = id;
            models.add(new ModelInfo(id, name, contains(input, "image"), input != null,
                    Math.max(0, row.optInt("context_length", 0))));
        }
        Collections.sort(models, Comparator.comparing(m -> m.name.toLowerCase(Locale.ROOT)));
        return models;
    }
    public boolean matches(String query, boolean imagesOnly) {
        return (!imagesOnly || supportsImages) &&
                (id.toLowerCase(Locale.ROOT).contains(query) || name.toLowerCase(Locale.ROOT).contains(query));
    }
}
