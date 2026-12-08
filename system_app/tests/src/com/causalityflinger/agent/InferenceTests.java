package com.causalityflinger.agent;

import android.test.InstrumentationTestCase;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.cert.Certificate;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

public final class InferenceTests extends InstrumentationTestCase {
  private static final String KEY = "instrumentation-fake-key-not-a-credential";

  private static ModelInfo model() {
    return new ModelInfo("example/vision", "Vision", true, true, 10000);
  }

  public void testValidImageCoordinates() throws Exception {
    OpenRouterTapClient.Tap tap =
        OpenRouterTapClient.parseTap(
            "{\"action\":\"TAP\",\"x\":0,\"y\":1495}", 672, 1496, "id", null);
    assertEquals(0, tap.x);
    assertEquals(1495, tap.y);
  }

  public void testInvalidDecisionsRejected() throws Exception {
    String[] invalid = {
      "{\"action\":\"SWIPE\",\"x\":2,\"y\":3}",
      "{\"action\":\"TAP\",\"x\":-1,\"y\":3}",
      "{\"action\":\"TAP\",\"x\":672,\"y\":3}",
      "{\"action\":\"TAP\",\"x\":2,\"y\":1496}",
      "{\"action\":\"TAP\",\"x\":2.5,\"y\":3}",
      "{\"action\":\"TAP\",\"x\":\"2\",\"y\":3}",
      "{\"action\":\"TAP\",\"x\":2,\"y\":3,\"shell\":\"ignored\"}",
      "[{\"action\":\"TAP\",\"x\":2,\"y\":3}]",
      "{\"action\":\"TAP\",\"x\":2,\"y\":3} {}"
    };
    for (String content : invalid) {
      boolean rejected = false;
      try {
        OpenRouterTapClient.parseTap(content, 672, 1496, "id", null);
      } catch (Exception expected) {
        rejected = true;
      }
      assertTrue("Invalid decision accepted", rejected);
    }
  }

  public void testUnknownVisionCapabilityNeverCallsNetwork() throws Exception {
    OpenRouterTapClient client =
        new OpenRouterTapClient(
            url -> {
              throw new AssertionError("Network called");
            });
    try {
      client.infer(
          KEY,
          new ModelInfo("example/unknown", "Unknown", false, false, 0),
          new byte[] {1},
          10,
          10,
          "tap");
      fail();
    } catch (IllegalArgumentException expected) {
    }
  }

  public void testHttpFailureDoesNotReadOrExposeBody() throws Exception {
    Fake connection = new Fake(401, "sensitive provider error");
    try {
      new OpenRouterTapClient(url -> connection).infer(KEY, model(), new byte[] {1}, 10, 10, "tap");
      fail();
    } catch (IOException expected) {
      assertEquals("Inference failed (HTTP 401)", expected.getMessage());
    }
    assertFalse(connection.read);
    assertTrue(connection.closed);
  }

  public void testStrictRequestAndSuccessfulResponse() throws Exception {
    String response =
        "{\"id\":\"completion-test\",\"usage\":{\"total_tokens\":4},\"choices\":[{\"finish_reason\":\"stop\",\"message\":{\"content\":\"{\\\"action\\\":\\\"TAP\\\",\\\"x\\\":2,\\\"y\\\":3}\"}}]}";
    Fake connection = new Fake(200, response);
    OpenRouterTapClient.Tap tap =
        new OpenRouterTapClient(url -> connection)
            .infer(KEY, model(), new byte[] {1, 2}, 10, 10, "tap requested button");
    assertEquals(2, tap.x);
    assertEquals("completion-test", tap.completionId);
    assertTrue(connection.closed);
    JSONObject request = new JSONObject(connection.sent.toString("UTF-8"));
    assertEquals("json_schema", request.getJSONObject("response_format").getString("type"));
    assertTrue(
        request.getJSONObject("response_format").getJSONObject("json_schema").getBoolean("strict"));
    assertEquals(2, request.getJSONArray("messages").length());
  }

  public void testSharedPromptAndFourFramesReachOpenRouterInOrder() throws Exception {
    org.json.JSONArray empty = new org.json.JSONArray();
    JSONObject observation =
        new JSONObject().put("width", 1080).put("height", 2400).put("elements", empty);
    JSONObject image =
        new JSONObject()
            .put("width", 576)
            .put("height", 1280)
            .put("original_width", 1080)
            .put("original_height", 2400);
    JSONObject compiled =
        AgentObservation.compile(
            "Tell me the network state", observation, empty, new JSONObject(), image);
    JSONObject message =
        new JSONObject().put("content", "{\"action_type\":\"answer\",\"text\":\"Wi-Fi off\"}");
    Fake connection =
        new Fake(
            200,
            new JSONObject()
                .put("id", "fixture")
                .put(
                    "choices",
                    new org.json.JSONArray()
                        .put(new JSONObject().put("finish_reason", "stop").put("message", message)))
                .toString());
    StepDecision decision =
        new OpenRouterTapClient(url -> connection)
            .inferShared(
                KEY,
                model(),
                compiled,
                java.util.Arrays.asList(
                    new byte[] {1}, new byte[] {2}, new byte[] {3}, new byte[] {4}),
                java.util.Arrays.asList(3, 2, 1, 0));
    assertEquals("model_answer", decision.termination);
    org.json.JSONArray messages =
        new JSONObject(connection.sent.toString("UTF-8")).getJSONArray("messages");
    assertEquals(compiled.getString("system"), messages.getJSONObject(0).getString("content"));
    org.json.JSONArray content = messages.getJSONObject(1).getJSONArray("content");
    assertEquals(9, content.length());
    assertEquals(compiled.getString("user"), content.getJSONObject(8).getString("text"));
    for (int i = 0; i < 4; i++) {
      assertEquals(
          com.causalityflinger.agent.core.AgentCore.screenLabel(3 - i),
          content.getJSONObject(i * 2).getString("text"));
      assertEquals(
          "data:image/png;base64,"
              + android.util.Base64.encodeToString(
                  new byte[] {(byte) (i + 1)}, android.util.Base64.NO_WRAP),
          content.getJSONObject(i * 2 + 1).getJSONObject("image_url").getString("url"));
    }
  }

  public void testAgentRequestsBridgePermission() {
    assertEquals(
        android.content.pm.PackageManager.PERMISSION_GRANTED,
        getInstrumentation()
            .getTargetContext()
            .checkSelfPermission("com.causalityflinger.permission.AUTOMATE_UI"));
  }

  public void testElementDecisionRejectsUnknownIdsAndCoordinates() throws Exception {
    java.util.Set<String> ids =
        new java.util.HashSet<>(java.util.Arrays.asList("e-good", "e-other"));
    assertEquals(
        "e-good",
        OpenRouterTapClient.parseElement(
                "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"e-good\"}", ids, "id", null)
            .elementId);
    String[] invalid = {
      "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"invented\"}",
      "{\"action\":\"TAP\",\"element_id\":\"e-good\"}",
      "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"e-good\",\"x\":20}",
      "{\"action\":\"CLICK_ELEMENT\",\"element_id\":null}",
      "[{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"e-good\"}]"
    };
    for (String content : invalid) {
      boolean rejected = false;
      try {
        OpenRouterTapClient.parseElement(content, ids, "id", null);
      } catch (Exception expected) {
        rejected = true;
      }
      assertTrue(rejected);
    }
  }

  public void testElementInferenceOnlyOffersCurrentEnabledClickTargets() throws Exception {
    com.causalityflinger.bridge.api.UiObservation observation =
        new com.causalityflinger.bridge.api.UiObservation();
    observation.observationId = "obs-test";
    observation.consistency = "COHERENT";
    observation.overlayExcluded = true;
    observation.foreground = new com.causalityflinger.bridge.api.ForegroundState();
    observation.foreground.packageName = "example.app";
    observation.foreground.width = 100;
    observation.foreground.height = 200;
    observation.elements = new com.causalityflinger.bridge.api.UiElement[3];
    for (int i = 0; i < 3; i++) {
      com.causalityflinger.bridge.api.UiElement e = new com.causalityflinger.bridge.api.UiElement();
      e.elementId = i == 0 ? "e-good" : "e-" + i;
      e.parentId = "";
      e.actions = new String[] {"CLICK"};
      e.visible = i != 2;
      e.enabled = i != 1;
      observation.elements[i] = e;
    }
    org.json.JSONObject response =
        new org.json.JSONObject()
            .put("id", "completion-elements")
            .put(
                "choices",
                new org.json.JSONArray()
                    .put(
                        new org.json.JSONObject()
                            .put("finish_reason", "stop")
                            .put(
                                "message",
                                new org.json.JSONObject()
                                    .put(
                                        "content",
                                        "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"e-good\"}"))));
    Fake connection = new Fake(200, response.toString());
    assertEquals(
        "e-good",
        new OpenRouterTapClient(url -> connection)
            .inferElement(
                KEY, model(), new byte[] {1}, 100, 200, observation, "Click requested button")
            .elementId);
    org.json.JSONObject body = new org.json.JSONObject(connection.sent.toString("UTF-8"));
    org.json.JSONObject properties =
        body.getJSONObject("response_format")
            .getJSONObject("json_schema")
            .getJSONObject("schema")
            .getJSONObject("properties");
    assertFalse(properties.has("x"));
    assertFalse(properties.has("y"));
    assertEquals(1, properties.getJSONObject("element_id").getJSONArray("enum").length());
    assertEquals(
        "e-good", properties.getJSONObject("element_id").getJSONArray("enum").getString(0));
    observation.consistency = "INCONSISTENT";
    try {
      new OpenRouterTapClient(
              url -> {
                throw new AssertionError("Network called");
              })
          .inferElement(KEY, model(), new byte[] {1}, 100, 200, observation, "Click");
      fail();
    } catch (IllegalArgumentException expected) {
    }
  }

  public void testStepContractAllowsOnlyKnownClicksOrEmptyCompletion() throws Exception {
    java.util.Set<String> allowed = new java.util.HashSet<>(java.util.Arrays.asList("e-known"));
    assertEquals(
        "DONE",
        OpenRouterTapClient.parseStep(
                "{\"action\":\"DONE\",\"element_id\":\"\"}", allowed, "id", null)
            .action);
    assertEquals(
        "e-known",
        OpenRouterTapClient.parseStep(
                "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"e-known\"}", allowed, "id", null)
            .elementId);
    String[] invalid = {
      "{\"action\":\"DONE\",\"element_id\":\"e-known\"}",
      "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"foreign\"}",
      "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"\"}",
      "{\"action\":\"SHELL\",\"element_id\":\"\"}",
      "{\"action\":\"DONE\",\"element_id\":\"\",\"x\":1}"
    };
    for (String text : invalid) {
      boolean rejected = false;
      try {
        OpenRouterTapClient.parseStep(text, allowed, "id", null);
      } catch (Exception error) {
        rejected = true;
      }
      assertTrue(text, rejected);
    }
  }

  private static final class Fake extends HttpsURLConnection {
    final int status;
    final byte[] bytes;
    final ByteArrayOutputStream sent = new ByteArrayOutputStream();
    boolean read, closed;

    Fake(int status, String body) throws Exception {
      super(new URL(OpenRouterClient.BASE));
      this.status = status;
      bytes = body.getBytes(StandardCharsets.UTF_8);
    }

    public OutputStream getOutputStream() {
      return sent;
    }

    public int getResponseCode() {
      return status;
    }

    public String getContentType() {
      return "application/json";
    }

    public InputStream getInputStream() {
      read = true;
      return new ByteArrayInputStream(bytes);
    }

    public String getCipherSuite() {
      return "TEST";
    }

    public Certificate[] getLocalCertificates() {
      return null;
    }

    public Certificate[] getServerCertificates() {
      return null;
    }

    public void disconnect() {
      closed = true;
    }

    public boolean usingProxy() {
      return false;
    }

    public void connect() {}
  }
}
