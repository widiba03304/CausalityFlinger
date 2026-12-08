package com.causalityflinger.agent;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** App-private credential-encrypted storage; never expose credentials through IPC or logs. */
public final class SettingsRepository {
  private final String alias;
  private final AtomicFile keyFile;
  private final SharedPreferences settings;

  public SettingsRepository(Context context) {
    this(context, "");
  }

  // Instrumentation uses isolated files, preferences and Keystore entries.
  SettingsRepository(Context context, String testSuffix) {
    if (!testSuffix.isEmpty() && !".test".equals(testSuffix))
      throw new IllegalArgumentException("Invalid namespace");
    alias = "causality.openrouter.v1" + testSuffix;
    keyFile =
        new AtomicFile(
            new File(context.getNoBackupFilesDir(), "openrouter-key" + testSuffix + ".enc"));
    settings = context.getSharedPreferences("agent_settings" + testSuffix, Context.MODE_PRIVATE);
  }

  public static boolean validKey(String key) {
    if (key == null || key.length() < 12 || key.length() > 512) return false;
    for (int i = 0; i < key.length(); i++)
      if (key.charAt(i) <= 32 || key.charAt(i) >= 127) return false;
    return true;
  }

  private SecretKey encryptionKey(boolean create) throws Exception {
    KeyStore store = KeyStore.getInstance("AndroidKeyStore");
    store.load(null);
    if (store.containsAlias(alias)) return (SecretKey) store.getKey(alias, null);
    if (!create) throw new GeneralSecurityException("Credential unavailable");
    KeyGenerator generator =
        KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
    generator.init(
        new KeyGenParameterSpec.Builder(
                alias, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true)
            .build());
    return generator.generateKey();
  }

  public synchronized boolean hasKey() {
    return keyFile.getBaseFile().isFile();
  }

  public synchronized void saveKey(String key) throws Exception {
    if (!validKey(key)) throw new IllegalArgumentException("Invalid credential");
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.ENCRYPT_MODE, encryptionKey(true));
    byte[] plain = key.getBytes(StandardCharsets.UTF_8);
    FileOutputStream stream = null;
    try {
      byte[] encrypted = cipher.doFinal(plain);
      stream = keyFile.startWrite();
      stream.write(1);
      stream.write(cipher.getIV().length);
      stream.write(cipher.getIV());
      stream.write(encrypted);
      keyFile.finishWrite(stream);
    } catch (Exception e) {
      if (stream != null) keyFile.failWrite(stream);
      throw e;
    } finally {
      Arrays.fill(plain, (byte) 0);
    }
  }

  public synchronized String readKey() throws Exception {
    if (!hasKey()) return null;
    byte[] bytes = keyFile.readFully();
    if (bytes.length < 30 || bytes.length > 1024 || bytes[0] != 1 || bytes[1] != 12)
      throw new GeneralSecurityException("Invalid credential envelope");
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.DECRYPT_MODE, encryptionKey(false), new GCMParameterSpec(128, bytes, 2, 12));
    byte[] plain = cipher.doFinal(bytes, 14, bytes.length - 14);
    try {
      return new String(plain, StandardCharsets.UTF_8);
    } finally {
      Arrays.fill(plain, (byte) 0);
    }
  }

  public synchronized void removeKey() throws Exception {
    keyFile.delete();
    if (keyFile.getBaseFile().exists()) throw new java.io.IOException("Credential deletion failed");
    KeyStore store = KeyStore.getInstance("AndroidKeyStore");
    store.load(null);
    store.deleteEntry(alias);
  }

  public ModelInfo selectedModel() {
    String id = settings.getString("model_id", "");
    if (!ModelInfo.validId(id)) return null;
    return new ModelInfo(
        id,
        settings.getString("model_name", id),
        settings.getBoolean("model_images", false),
        settings.getBoolean("model_known", false),
        settings.getInt("model_context", 0));
  }

  public void selectModel(ModelInfo model) throws java.io.IOException {
    if (!ModelInfo.validId(model.id)) throw new IllegalArgumentException("Invalid model ID");
    boolean saved =
        settings
            .edit()
            .putString("model_id", model.id)
            .putString("model_name", model.name)
            .putBoolean("model_images", model.supportsImages)
            .putBoolean("model_known", model.capabilitiesKnown)
            .putInt("model_context", model.contextLength)
            .commit();
    if (!saved) throw new java.io.IOException("Settings write failed");
  }

  public String backend() {
    String id = settings.getString("backend", "openrouter");
    return "llama_cpp".equals(id) || "litert_lm".equals(id) ? id : "openrouter";
  }

  public void selectBackend(String backend) throws java.io.IOException {
    if (!"openrouter".equals(backend)
        && !"llama_cpp".equals(backend)
        && !"litert_lm".equals(backend)) throw new IllegalArgumentException("Unknown backend");
    if (!settings.edit().putString("backend", backend).commit())
      throw new java.io.IOException("Settings write failed");
  }

  public boolean ready(Context context) {
    if ("litert_lm".equals(backend())) return new LocalModelRepository(context, true).ready();
    if ("llama_cpp".equals(backend())) return new LocalModelRepository(context).ready();
    ModelInfo model = selectedModel();
    return hasKey() && model != null && model.capabilitiesKnown && model.supportsImages;
  }
}
