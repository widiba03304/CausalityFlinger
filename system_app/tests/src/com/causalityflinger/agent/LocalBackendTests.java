package com.causalityflinger.agent;

import android.content.*;
import android.os.*;
import android.test.InstrumentationTestCase;
import com.causalityflinger.agent.local.*;
import com.causalityflinger.bridge.api.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

public final class LocalBackendTests extends InstrumentationTestCase {
  public void testToolbarContentDescriptionIsIncludedAsPageContext() throws Exception {
    UiObservation o = observation();
    UiElement title = o.elements[3];
    title.parentId = "";
    title.text = "";
    title.contentDescription = "Accessibility";
    title.resourceId = "com.android.settings:id/collapsing_toolbar";
    LocalPrompt p = new LocalPrompt(o, "Open Accessibility", new JSONArray());
    JSONObject data = new JSONObject(p.user.substring(0, p.user.lastIndexOf("\nChoose")));
    assertEquals("Accessibility", data.getJSONArray("current_page_title_candidates").getString(0));
    assertEquals("Accessibility", data.getJSONArray("screen_text").getString(0));
  }

  static UiObservation scrollObservation(boolean down, boolean up) {
    UiObservation o = observation();
    o.elements = Arrays.copyOf(o.elements, 5);
    UiElement list = new UiElement();
    list.elementId = "real-list";
    list.parentId = "";
    list.className = "android.widget.ScrollView";
    list.visible = true;
    list.enabled = true;
    list.scrollable = true;
    list.left = 0;
    list.top = 10;
    list.right = 100;
    list.bottom = 190;
    ArrayList<String> actions = new ArrayList<>();
    if (down) actions.add("SCROLL_FORWARD");
    if (up) actions.add("SCROLL_BACKWARD");
    list.actions = actions.toArray(new String[0]);
    o.elements[4] = list;
    return o;
  }

  public void testScrollParserAllowsOnlyObservedContainersAndDirections() throws Exception {
    LocalPrompt p = new LocalPrompt(scrollObservation(true, false), "Find System", new JSONArray());
    StepDecision d = p.resolveCompact("[\"SCROLL_DOWN\",\"s0\"]", "id", null);
    assertEquals("SCROLL_DOWN", d.action);
    assertEquals("real-list", d.elementId);
    assertTrue("[\"SCROLL_DOWN\",\"s0\"]".matches(p.compactRegex()));
    assertFalse("[\"SCROLL_UP\",\"s0\"]".matches(p.compactRegex()));
    for (String bad :
        new String[] {
          "[\"SCROLL_UP\",\"s0\"]",
          "[\"SCROLL_DOWN\",\"t0\"]",
          "[\"CLICK\",\"s0\"]",
          "[\"SCROLL_DOWN\",\"s1\"]",
          "[\"SCROLL_DOWN\",0]",
          "[\"SCROLL_DOWN\",\"s0\",1]"
        }) {
      try {
        p.resolveCompact(bad, "id", null);
        fail(bad);
      } catch (IllegalArgumentException expected) {
      }
    }
  }

  public void testScrollGeometryStaysInsideObservedContainerAndRechecksDirection()
      throws Exception {
    UiObservation o = scrollObservation(true, true);
    UiElement node = o.elements[4];
    ActionRequest down = new ActionRequest(), up = new ActionRequest();
    ScrollAction.configure(down, node, o.foreground, "SCROLL_DOWN");
    ScrollAction.configure(up, node, o.foreground, "SCROLL_UP");
    assertEquals("SWIPE", down.type);
    assertTrue(down.y > down.y2);
    assertTrue(up.y < up.y2);
    assertTrue(
        down.x > node.left
            && down.x < node.right
            && down.y > node.top
            && down.y < node.bottom
            && down.y2 > node.top
            && down.y2 < node.bottom);
    node.enabled = false;
    try {
      ScrollAction.configure(new ActionRequest(), node, o.foreground, "SCROLL_DOWN");
      fail();
    } catch (java.io.IOException expected) {
      assertEquals("SCROLL_UNAVAILABLE", expected.getMessage());
    }
  }

  public void testScrollOnlyScreenIsSupportedAndDisabledContainersAreOmitted() throws Exception {
    UiObservation o = scrollObservation(true, false);
    for (int i = 0; i < 4; i++) o.elements[i].enabled = false;
    LocalPrompt p = new LocalPrompt(o, "Find an off-screen item", new JSONArray());
    assertTrue(p.aliases.isEmpty());
    assertEquals(1, p.scrollAliases.size());
    assertEquals("real-list", p.resolveCompact("[\"SCROLL_DOWN\",\"s0\"]", "id", null).elementId);
    o.elements[4].visible = false;
    try {
      new LocalPrompt(o, "Find an off-screen item", new JSONArray());
      fail();
    } catch (java.io.IOException expected) {
      assertEquals("CAPABILITY_MISMATCH", expected.getMessage());
    }
  }

  public void testScrollFeedbackIgnoresFreshIdsAndReportsContentChanges() throws Exception {
    UiObservation before = scrollObservation(true, false), after = scrollObservation(true, false);
    for (UiElement e : after.elements) {
      e.elementId = "fresh-" + e.elementId;
      if (!e.parentId.isEmpty()) e.parentId = "fresh-" + e.parentId;
    }
    assertTrue(ObservationReconciler.sameScreen(before, after));
    after.elements[0].text = "Different visible item";
    assertFalse(ObservationReconciler.sameScreen(before, after));
    JSONArray history =
        new JSONArray()
            .put(
                new JSONObject()
                    .put("action", "SCROLL_DOWN")
                    .put("label", "SCROLL_DOWN")
                    .put("visible_content_changed", false));
    LocalPrompt p = new LocalPrompt(before, "Find System", history);
    JSONObject data = new JSONObject(p.user.substring(0, p.user.lastIndexOf("\nChoose")));
    assertFalse(
        data.getJSONArray("recent_actions").getJSONObject(0).getBoolean("visible_content_changed"));
    assertTrue(
        data.getJSONArray("scroll_containers").getJSONObject(0).getBoolean("can_scroll_down"));
  }

  public void testModelProviderDeniesAgentUidEvenThoughItOwnsProvider() throws Exception {
    try (android.os.ParcelFileDescriptor ignored =
        getInstrumentation()
            .getTargetContext()
            .getContentResolver()
            .openFileDescriptor(LocalModelProvider.GEMMA, "r")) {
      fail("Only the separate inference UID may open the model provider");
    } catch (SecurityException expected) {
    }
  }

  public void testPageTitleCandidatesExcludePreferenceRowTitles() throws Exception {
    UiObservation o = observation();
    o.elements[1].resourceId = "android:id/title";
    o.elements[3].parentId = "";
    o.elements[3].text = "Display";
    o.elements[3].resourceId = "android:id/action_bar_title";
    LocalPrompt p = new LocalPrompt(o, "Open Display", new JSONArray());
    JSONObject data = new JSONObject(p.user.substring(0, p.user.lastIndexOf("\nChoose")));
    assertEquals(1, data.getJSONArray("current_page_title_candidates").length());
    assertEquals("Display", data.getJSONArray("current_page_title_candidates").getString(0));
  }

  public void testCompactDecisionRejectsForeignTargetsTypesAndTrailingData() throws Exception {
    LocalPrompt p = new LocalPrompt(observation(), "Open Display", new JSONArray());
    assertEquals("real-1", p.resolveCompact("[\"CLICK\",\"t1\"]", "id", null).elementId);
    assertEquals("DONE", p.resolveCompact("[\"DONE\"]", "id", null).action);
    assertEquals("STOP", p.resolveCompact("[\"STOP\"]", "id", null).action);
    assertTrue("[\"CLICK\",\"t1\"]".matches(p.compactRegex()));
    for (String bad :
        new String[] {
          "[\"CLICK\",\"t2\"]",
          "[\"CLICK\",\"real-1\"]",
          "[\"CLICK\",1]",
          "[\"DONE\",\"t1\"]",
          "[\"DONE\"] {}",
          "[\"tap\",\"t1\"]",
          "[true]"
        }) {
      try {
        p.resolveCompact(bad, "id", null);
        fail(bad);
      } catch (IllegalArgumentException expected) {
      }
    }
  }

  public void testLiteRtRejectsUnreviewedBundleWithoutChangingSelection() throws Exception {
    Context context = getInstrumentation().getTargetContext();
    LocalModelRepository repo = new LocalModelRepository(context, ".test", true);
    try {
      repo.importModel(new java.io.ByteArrayInputStream(new byte[1024]), "foreign.litertlm");
      fail();
    } catch (java.io.IOException expected) {
      assertEquals("MODEL_HASH_MISMATCH", expected.getMessage());
    }
    assertFalse(repo.ready());
    assertEquals("", repo.identity());
  }

  public void testLiteRtSchemaListsOnlyCurrentAliases() throws Exception {
    LocalPrompt prompt = new LocalPrompt(observation(), "Open Display", new JSONArray());
    JSONObject schema = new JSONObject(prompt.schema());
    JSONArray ids =
        schema.getJSONObject("properties").getJSONObject("element_id").getJSONArray("enum");
    assertEquals(3, ids.length());
    assertEquals("t0", ids.getString(0));
    assertEquals("t1", ids.getString(1));
    assertEquals("", ids.getString(2));
    assertFalse(schema.getBoolean("additionalProperties"));
    String valid = "{\"reason\":\"Already selected.\",\"action\":\"DONE\",\"element_id\":\"\"}";
    assertTrue(valid.matches(prompt.regex()));
    assertFalse(
        valid.replace("\"element_id\":\"\"", "\"element_id\":\"foreign\"").matches(prompt.regex()));
    assertFalse(
        "{\"action\":\"DONE\",\"reason\":\"x\",\"element_id\":\"\"}".matches(prompt.regex()));
  }

  static UiObservation observation() {
    UiObservation o = new UiObservation();
    o.observationId = "test-observation";
    o.consistency = "COHERENT";
    o.overlayExcluded = true;
    o.foreground = new ForegroundState();
    o.foreground.packageName = "com.android.settings";
    o.foreground.width = 100;
    o.foreground.height = 200;
    o.elements = new UiElement[4];
    for (int i = 0; i < 4; i++) {
      UiElement e = new UiElement();
      e.elementId = "real-" + i;
      e.parentId = "";
      e.text = "";
      e.contentDescription = "";
      e.resourceId = "";
      e.className = "android.view.View";
      e.visible = true;
      e.enabled = true;
      e.actions = new String[] {"CLICK"};
      o.elements[i] = e;
    }
    o.elements[0].text = "Network & internet";
    o.elements[1].text = "Display";
    o.elements[2].text = "Do not choose this disabled element";
    o.elements[2].enabled = false;
    o.elements[3].actions = new String[0];
    o.elements[3].parentId = "real-1";
    o.elements[3].text = "Brightness, screen timeout";
    return o;
  }

  public void testLocalAliasesRevalidateWithinCurrentObservation() throws Exception {
    LocalPrompt p = new LocalPrompt(observation(), "Open Display", new JSONArray());
    assertEquals(2, p.aliases.size());
    assertEquals(
        "real-1",
        p.resolve("{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"t1\"}", "id", null).elementId);
    assertTrue(p.user.contains("Brightness, screen timeout"));
    assertTrue(p.user.contains("accessibility_text_only"));
    for (String invalid :
        new String[] {
          "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"real-1\"}",
          "{\"action\":\"CLICK_ELEMENT\",\"element_id\":\"t2\"}",
          "{\"action\":\"DONE\",\"element_id\":\"t1\"}"
        }) {
      try {
        p.resolve(invalid, "id", null);
        fail();
      } catch (IllegalArgumentException expected) {
      }
    }
  }

  public void testLocalComparisonIsStrippedAndTrailingDataRejected() throws Exception {
    LocalPrompt p = new LocalPrompt(observation(), "Open Display", new JSONArray());
    StepDecision decision =
        p.resolve(
            "{\"reason\":\"Open requested"
                + " page\",\"action\":\"CLICK_ELEMENT\",\"element_id\":\"t1\"}",
            "id",
            null);
    assertEquals("real-1", decision.elementId);
    try {
      p.resolve("{\"action\":\"DONE\",\"element_id\":\"\"} {}", "id", null);
      fail();
    } catch (IllegalArgumentException expected) {
    }
  }

  public void testNestedCheckedStateAndOmissionModeAreExplicit() throws Exception {
    UiObservation o = observation();
    o.elements[3].checked = true;
    LocalPrompt p = new LocalPrompt(o, "Keep current value", new JSONArray());
    JSONObject data = new JSONObject(p.user.substring(0, p.user.lastIndexOf("\nChoose")));
    assertEquals("CHECKED", data.getJSONArray("targets").getJSONObject(1).getString("state"));
    assertTrue(data.getJSONArray("targets").getJSONObject(1).getBoolean("already_selected"));
    assertTrue(data.getJSONArray("current_selected_values").getString(0).contains("Display"));
    assertEquals("UNCHECKED", data.getJSONArray("targets").getJSONObject(0).getString("state"));
    assertTrue(data.getJSONObject("omissions").has("images"));
  }

  public void testSlowDecisionRebindsOnlyIdenticalSemanticObservation() throws Exception {
    UiObservation source = observation(), current = observation();
    for (UiElement e : current.elements) {
      e.elementId = "fresh-" + e.elementId;
      if (!e.parentId.isEmpty()) e.parentId = "fresh-" + e.parentId;
    }
    assertEquals("fresh-real-1", ObservationReconciler.rebind(source, current, "real-1"));
    assertEquals("", ObservationReconciler.rebind(source, current, ""));
  }

  public void testSlowDecisionRejectsChangedTargetStateGeometryAndTask() throws Exception {
    UiObservation source = observation();
    for (int change = 0; change < 5; change++) {
      UiObservation current = observation();
      if (change == 0) current.elements[1].text = "Different target";
      if (change == 1) current.elements[1].checked = true;
      if (change == 2) current.elements[1].left = 20;
      if (change == 3) current.elements[3].parentId = "real-0";
      if (change == 4) current.foreground.taskId = 500;
      try {
        ObservationReconciler.rebind(source, current, "real-1");
        fail();
      } catch (java.io.IOException expected) {
        assertEquals("STALE_OBSERVATION", expected.getMessage());
      }
    }
  }

  public void testCompactContextKeepsPageTitleAndRemovesDuplicateButtonText() throws Exception {
    UiObservation o = observation();
    UiElement title = new UiElement();
    title.elementId = "title";
    title.parentId = "";
    title.text = "Current page";
    title.visible = true;
    title.enabled = true;
    title.actions = new String[0];
    o.elements = java.util.Arrays.copyOf(o.elements, 5);
    o.elements[4] = title;
    JSONArray history =
        new JSONArray()
            .put(
                new JSONObject()
                    .put("label", "Opened previous")
                    .put("text", "raw-content")
                    .put("input_state", "COMPLETED"));
    LocalPrompt prompt = new LocalPrompt(o, "Open Display", history);
    JSONObject data = new JSONObject(prompt.user.substring(0, prompt.user.lastIndexOf("\nChoose")));
    assertTrue(data.getJSONArray("screen_text").toString().contains("Current page"));
    assertFalse(data.getJSONArray("screen_text").toString().contains("Brightness, screen timeout"));
    assertTrue(data.getJSONArray("targets").toString().contains("Brightness, screen timeout"));
    assertEquals(
        "Opened previous",
        data.getJSONArray("completed_input_labels_not_success_proof").getString(0));
    assertFalse(prompt.user.contains("raw-content"));
  }

  public void testTextOnlyBackendRejectsImagesBeforeLoadingModel() throws Exception {
    LocalDecisionBackend backend =
        new LocalDecisionBackend(getInstrumentation().getTargetContext());
    try {
      backend.infer(
          new byte[] {1},
          1,
          1,
          observation(),
          "Open Display",
          new JSONArray(),
          SystemClock.elapsedRealtime() + 10000,
          () -> false);
      fail();
    } catch (java.io.IOException expected) {
      assertEquals("CAPABILITY_MISMATCH", expected.getMessage());
    } finally {
      backend.close();
    }
  }

  public void testBackendChoiceIsPersistentAndRejectsUnknownProviders() throws Exception {
    Context context = getInstrumentation().getTargetContext();
    SettingsRepository r = new SettingsRepository(context, ".test");
    try {
      r.selectBackend("llama_cpp");
      assertEquals("llama_cpp", new SettingsRepository(context, ".test").backend());
      r.selectBackend("openrouter");
      assertEquals("openrouter", r.backend());
      try {
        r.selectBackend("arbitrary");
        fail();
      } catch (IllegalArgumentException expected) {
      }
    } finally {
      context.getSharedPreferences("agent_settings.test", 0).edit().clear().commit();
    }
  }

  public void testBadModelImportPreservesExistingSelection() throws Exception {
    LocalModelRepository r =
        new LocalModelRepository(getInstrumentation().getTargetContext(), ".test");
    r.remove();
    try {
      r.importModel(new java.io.ByteArrayInputStream(new byte[1024 * 1024]), "invalid.gguf");
      fail();
    } catch (java.io.IOException expected) {
      assertEquals("MODEL_INVALID", expected.getMessage());
    }
    assertFalse(r.ready());
    assertEquals(0, r.directory.list().length);
    r.remove();
  }

  public void testLocalServiceHasNoNetworkOrInputPermission() throws Exception {
    Context context = getInstrumentation().getTargetContext();
    CountDownLatch latch = new CountDownLatch(1);
    ILocalLlama[] service = {null};
    ServiceConnection connection =
        new ServiceConnection() {
          public void onServiceConnected(ComponentName name, IBinder binder) {
            service[0] = ILocalLlama.Stub.asInterface(binder);
            latch.countDown();
          }

          public void onServiceDisconnected(ComponentName name) {}
        };
    assertTrue(
        context.bindService(
            LocalLlamaService.bindingIntent(context), connection, Context.BIND_AUTO_CREATE));
    try {
      assertTrue(latch.await(10, TimeUnit.SECONDS));
      JSONObject caps = new JSONObject(service[0].capabilities());
      assertEquals("llama_cpp", caps.getString("backend"));
      assertEquals("OpenCL", caps.getString("compute_engine"));
      assertTrue(caps.getBoolean("opencl_required"));
      assertTrue(caps.getString("selinux_domain").startsWith("u:r:isolated_compute_app:"));
      assertFalse(caps.getBoolean("supports_images"));
      assertFalse(caps.getBoolean("internet_granted"));
      assertFalse(caps.getBoolean("input_granted"));
      assertTrue(caps.getInt("uid") != android.os.Process.myUid());
    } finally {
      context.unbindService(connection);
    }
  }
}
