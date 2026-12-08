package com.causalityflinger.agent;

import android.content.Context;
import android.test.InstrumentationTestCase;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.cert.Certificate;
import java.util.List;
import javax.net.ssl.HttpsURLConnection;

/** Device tests use a separate credential namespace, never the user's saved API key. */
public class SettingsTests extends InstrumentationTestCase {
  private static final String FAKE_KEY = "sk-or-v1-instrumentation-not-a-real-api-key";
  private SettingsRepository repository;
  private Context context;

  @Override
  protected void setUp() throws Exception {
    super.setUp();
    context = getInstrumentation().getTargetContext();
    repository = new SettingsRepository(context, ".test");
    repository.removeKey();
    context.getSharedPreferences("agent_settings.test", 0).edit().clear().commit();
  }

  @Override
  protected void tearDown() throws Exception {
    repository.removeKey();
    context.getSharedPreferences("agent_settings.test", 0).edit().clear().commit();
    super.tearDown();
  }

  public void testCredentialEncryptedAndReopened() throws Exception {
    repository.saveKey(FAKE_KEY);
    assertTrue(repository.hasKey());
    assertEquals(FAKE_KEY, new SettingsRepository(context, ".test").readKey());
    byte[] stored =
        Files.readAllBytes(
            new File(context.getNoBackupFilesDir(), "openrouter-key.test.enc").toPath());
    assertFalse(new String(stored, StandardCharsets.ISO_8859_1).contains(FAKE_KEY));
  }

  public void testCredentialReplacementAndDeletion() throws Exception {
    repository.saveKey(FAKE_KEY);
    repository.saveKey(FAKE_KEY + "-replacement");
    assertEquals(FAKE_KEY + "-replacement", repository.readKey());
    repository.removeKey();
    assertFalse(repository.hasKey());
    assertNull(repository.readKey());
  }

  public void testCredentialTamperingIsRejected() throws Exception {
    repository.saveKey(FAKE_KEY);
    File file = new File(context.getNoBackupFilesDir(), "openrouter-key.test.enc");
    byte[] stored = Files.readAllBytes(file.toPath());
    stored[stored.length - 1] ^= 1;
    Files.write(file.toPath(), stored);
    try {
      repository.readKey();
      fail("Tampered credential accepted");
    } catch (java.security.GeneralSecurityException expected) {
    }
  }

  public void testCredentialValidationRejectsHeaderInjection() {
    assertFalse(SettingsRepository.validKey(""));
    assertFalse(SettingsRepository.validKey(FAKE_KEY + "\r\nX: y"));
    assertFalse(SettingsRepository.validKey(" " + FAKE_KEY));
    assertTrue(SettingsRepository.validKey(FAKE_KEY));
  }

  public void testModelSelectionSurvivesRepositoryRecreation() throws Exception {
    ModelInfo model = new ModelInfo("example/vision-model", "Vision model", true, true, 65536);
    repository.selectModel(model);
    ModelInfo loaded = new SettingsRepository(context, ".test").selectedModel();
    assertEquals(model.id, loaded.id);
    assertEquals(model.name, loaded.name);
    assertTrue(loaded.supportsImages);
    assertTrue(loaded.capabilitiesKnown);
    assertEquals(65536, loaded.contextLength);
    repository.selectModel(new ModelInfo("example/manual", "example/manual", false, false, 0));
    assertFalse(repository.selectedModel().capabilitiesKnown);
  }

  public void testInvalidModelIdsRejected() {
    assertFalse(ModelInfo.validId(""));
    assertFalse(ModelInfo.validId("missing-provider"));
    assertFalse(ModelInfo.validId("https://evil.example/model"));
    assertFalse(ModelInfo.validId("example/model name"));
    assertTrue(ModelInfo.validId("example/model-v1:free"));
  }

  public void testCatalogParsesModalitiesAndDeduplicates() throws Exception {
    String json =
        "{\"data\":["
            + "{\"id\":\"example/vision\",\"name\":\"Vision\",\"context_length\":64000,\"architecture\":{\"input_modalities\":[\"text\",\"image\"],\"output_modalities\":[\"text\"]}},"
            + "{\"id\":\"example/text\",\"name\":\"Text\",\"architecture\":{\"input_modalities\":[\"text\"],\"output_modalities\":[\"text\"]}},{\"id\":\"example/vision\"},{\"id\":\"bad"
            + " id\"},"
            + "{\"id\":\"example/image-output\",\"architecture\":{\"output_modalities\":[\"image\"]}}]}";
    List<ModelInfo> models = ModelInfo.parseCatalog(json);
    assertEquals(2, models.size());
    assertEquals("example/text", models.get(0).id);
    ModelInfo vision = models.get(1);
    assertTrue(vision.matches("vision", true));
    assertFalse(models.get(0).matches("", true));
    assertEquals(64000, vision.contextLength);
  }

  public void testMalformedCatalogFailsExplicitly() {
    try {
      ModelInfo.parseCatalog("{\"error\":\"bad\"}");
      fail("Malformed catalog accepted");
    } catch (org.json.JSONException expected) {
    }
  }

  public void testModelsDoesNotSendCredentialAndDisablesRedirects() throws Exception {
    FakeConnection connection = new FakeConnection(200, "{\"data\":[]}");
    new OpenRouterClient(
            url -> {
              assertEquals(OpenRouterClient.BASE + "/models", url.toString());
              return connection;
            })
        .models();
    assertNull(connection.getRequestProperty("Authorization"));
    assertFalse(connection.getInstanceFollowRedirects());
    assertEquals("GET", connection.getRequestMethod());
    assertTrue(connection.closed);
  }

  public void testKeyCheckUsesBearerAndMetadataOnly() throws Exception {
    FakeConnection connection = new FakeConnection(200, "{\"data\":{\"label\":\"test\"}}");
    new OpenRouterClient(
            url -> {
              assertEquals(OpenRouterClient.BASE + "/key", url.toString());
              return connection;
            })
        .checkKey(FAKE_KEY);
    assertEquals("Bearer " + FAKE_KEY, connection.getRequestProperty("Authorization"));
    assertTrue(connection.closed);
  }

  public void testServerErrorsAreRedacted() throws Exception {
    FakeConnection connection = new FakeConnection(401, "secret echo " + FAKE_KEY);
    try {
      new OpenRouterClient(url -> connection).checkKey(FAKE_KEY);
      fail("401 accepted");
    } catch (OpenRouterClient.Failure e) {
      assertEquals(R.string.auth_error, e.messageRes);
      assertFalse(e.getMessage().contains(FAKE_KEY));
    }
    assertFalse(connection.bodyRead);
    assertTrue(connection.closed);
  }

  public void testRedirectDoesNotForwardBearer() throws Exception {
    FakeConnection connection = new FakeConnection(302, "");
    try {
      new OpenRouterClient(url -> connection).checkKey(FAKE_KEY);
      fail("Redirect accepted");
    } catch (OpenRouterClient.Failure e) {
      assertEquals(R.string.response_error, e.messageRes);
    }
    assertFalse(connection.getInstanceFollowRedirects());
    assertFalse(connection.bodyRead);
  }

  public void testOversizeResponseRejected() throws Exception {
    FakeConnection connection = new FakeConnection(200, "{}");
    connection.length = OpenRouterClient.MAX_RESPONSE_BYTES + 1L;
    try {
      new OpenRouterClient(url -> connection).models();
      fail("Oversize accepted");
    } catch (OpenRouterClient.Failure e) {
      assertEquals(R.string.response_error, e.messageRes);
    }
    assertFalse(connection.bodyRead);
  }

  public void testInvalidKeyMetadataRejected() throws Exception {
    FakeConnection connection = new FakeConnection(200, "{\"data\":{}}");
    try {
      new OpenRouterClient(url -> connection).checkKey(FAKE_KEY);
      fail("Empty metadata accepted");
    } catch (OpenRouterClient.Failure e) {
      assertEquals(R.string.response_error, e.messageRes);
    }
  }

  public void testInstalledAsPlatformSignedSystemAppWithOwnUid() throws Exception {
    android.content.pm.ApplicationInfo info = context.getApplicationInfo();
    assertTrue((info.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) != 0);
    String expectedDirectory =
        new java.io.File("/system_ext/priv-app/CausalityAgent").getCanonicalPath() + "/";
    assertTrue(
        new java.io.File(info.sourceDir).getCanonicalPath().startsWith(expectedDirectory)
            || ((info.flags & android.content.pm.ApplicationInfo.FLAG_UPDATED_SYSTEM_APP) != 0
                && info.sourceDir.startsWith("/data/app/")));
    assertEquals(
        android.content.pm.PackageManager.SIGNATURE_MATCH,
        context.getPackageManager().checkSignatures("android", context.getPackageName()));
    assertTrue(info.uid != android.os.Process.SYSTEM_UID);
  }

  public void testInvalidKeyUiAndCaptureProtection() throws Exception {
    android.content.Intent intent =
        new android.content.Intent(context, SettingsActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
    SettingsActivity activity = (SettingsActivity) getInstrumentation().startActivitySync(intent);
    getInstrumentation().waitForIdleSync();
    // Repository startup finishes asynchronously; drain the app IO executor first.
    UiSupport.IO.submit(() -> {}).get(30, java.util.concurrent.TimeUnit.SECONDS);
    getInstrumentation().waitForIdleSync();
    getInstrumentation()
        .runOnMainSync(
            () -> {
              android.widget.EditText input = activity.findViewById(R.id.api_key);
              input.setText("bad");
              assertTrue(
                  (activity.getWindow().getAttributes().flags
                          & android.view.WindowManager.LayoutParams.FLAG_SECURE)
                      != 0);
              activity.findViewById(R.id.save_key).performClick();
              assertNotNull(input.getError());
              input.setText("");
              assertEquals(
                  0,
                  activity.getWindow().getAttributes().flags
                      & android.view.WindowManager.LayoutParams.FLAG_SECURE);
              activity.finish();
            });
  }

  private static final class FakeConnection extends HttpsURLConnection {
    final int status;
    final byte[] bytes;
    boolean closed, bodyRead;
    long length = -1;

    FakeConnection(int status, String body) throws Exception {
      super(new URL(OpenRouterClient.BASE));
      this.status = status;
      bytes = body.getBytes(StandardCharsets.UTF_8);
    }

    public int getResponseCode() {
      return status;
    }

    public String getContentType() {
      return "application/json; charset=utf-8";
    }

    public long getContentLengthLong() {
      return length;
    }

    public InputStream getInputStream() {
      bodyRead = true;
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
