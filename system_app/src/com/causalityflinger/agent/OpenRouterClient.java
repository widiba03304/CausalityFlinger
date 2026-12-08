package com.causalityflinger.agent;

import org.json.JSONException;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;

/** Only configuration endpoints. No prompts, inference calls, or arbitrary base URLs. */
public final class OpenRouterClient {
    static final String BASE = "https://openrouter.ai/api/v1";
    static final int MAX_RESPONSE_BYTES = 8 * 1024 * 1024;
    interface ConnectionFactory { HttpsURLConnection open(URL url) throws Exception; }
    private final ConnectionFactory factory;
    public OpenRouterClient() { this(url -> (HttpsURLConnection) url.openConnection()); }
    OpenRouterClient(ConnectionFactory factory) { this.factory = factory; }
    public static final class Failure extends Exception {
        public final int messageRes;
        Failure(int messageRes) { super("OpenRouter request failed"); this.messageRes = messageRes; }
    }
    private String get(String path, String key) throws Failure {
        HttpsURLConnection connection = null;
        try {
            connection = factory.open(new URL(BASE + path));
            connection.setRequestMethod("GET"); connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(10000); connection.setReadTimeout(20000);
            connection.setRequestProperty("Accept", "application/json");
            if (key != null) connection.setRequestProperty("Authorization", "Bearer " + key);
            int code = connection.getResponseCode();
            // Never surface server error bodies: they may contain credential fragments.
            if (code == 401 || code == 403) throw new Failure(R.string.auth_error);
            if (code == 429) throw new Failure(R.string.rate_error);
            if (code >= 500) throw new Failure(R.string.provider_error);
            if (code != 200) throw new Failure(R.string.response_error);
            String type = connection.getContentType();
            if (type == null || !type.toLowerCase(java.util.Locale.ROOT).contains("application/json"))
                throw new Failure(R.string.response_error);
            if (connection.getContentLengthLong() > MAX_RESPONSE_BYTES) throw new Failure(R.string.response_error);
            try (InputStream stream = connection.getInputStream(); ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[8192]; int count;
                while ((count = stream.read(buffer)) != -1) {
                    if (bytes.size() + count > MAX_RESPONSE_BYTES) throw new Failure(R.string.response_error);
                    bytes.write(buffer, 0, count);
                }
                return new String(bytes.toByteArray(), StandardCharsets.UTF_8);
            }
        } catch (Failure e) { throw e; }
        catch (Exception e) { throw new Failure(R.string.network_error); }
        finally { if (connection != null) connection.disconnect(); }
    }
    public String models() throws Failure { return get("/models", null); }
    public void checkKey(String key) throws Failure {
        if (!SettingsRepository.validKey(key)) throw new Failure(R.string.key_invalid);
        String response = get("/key", key);
        try {
            JSONObject data = new JSONObject(response).getJSONObject("data");
            if (data.length() == 0) throw new JSONException("Empty key metadata");
        } catch (JSONException e) { throw new Failure(R.string.response_error); }
    }
}
