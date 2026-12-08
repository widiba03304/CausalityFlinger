package com.causalityflinger.agent;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.StatFs;
import java.io.*;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** Imported models are private, content-addressed and handed to the backend as read-only FDs. */
final class LocalModelRepository {
  private static final java.util.concurrent.atomic.AtomicBoolean importing =
      new java.util.concurrent.atomic.AtomicBoolean();
  static final long MAX_BYTES = 4L * 1024 * 1024 * 1024;
  final File directory;
  private final SharedPreferences prefs;
  private final boolean liteRt;

  LocalModelRepository(Context context) {
    this(context, "");
  }

  LocalModelRepository(Context context, String suffix) {
    this(context, suffix, false);
  }

  LocalModelRepository(Context context, boolean liteRt) {
    this(context, "", liteRt);
  }

  LocalModelRepository(Context context, String suffix, boolean liteRt) {
    if (!suffix.isEmpty() && !".test".equals(suffix)) throw new IllegalArgumentException();
    this.liteRt = liteRt;
    directory =
        new File(
            context.getNoBackupFilesDir(), (liteRt ? "litert-models" : "local-models") + suffix);
    prefs = context.getSharedPreferences((liteRt ? "litert_model" : "local_model") + suffix, 0);
  }

  File selectedFile() {
    String hash = prefs.getString("sha256", "");
    return hash.matches("[a-f0-9]{64}")
        ? new File(directory, hash + (liteRt ? ".litertlm" : ".gguf"))
        : null;
  }

  boolean ready() {
    if (importing.get()) return false;
    if (liteRt) {
      GemmaModel selected = GemmaModel.find(identity());
      return selected != null && installed(selected);
    }
    File f = selectedFile();
    return f != null && f.isFile() && f.length() == prefs.getLong("bytes", -1);
  }

  String identity() {
    return prefs.getString("sha256", "");
  }

  String name() {
    GemmaModel gemma = liteRt ? GemmaModel.find(identity()) : null;
    return gemma == null ? prefs.getString("name", "") : gemma.label;
  }

  String modelId() {
    GemmaModel gemma = liteRt ? GemmaModel.find(identity()) : null;
    return gemma == null ? "local/" + identity() : gemma.repository + "@" + gemma.sha256;
  }

  private boolean installed(GemmaModel model) {
    File file = new File(directory, model.sha256 + ".litertlm");
    return file.isFile() && file.length() == model.bytes;
  }

  List<GemmaModel> installedGemmaModels() {
    List<GemmaModel> models = new ArrayList<>();
    if (liteRt)
      for (GemmaModel model : GemmaModel.values()) if (installed(model)) models.add(model);
    return models;
  }

  void selectGemma(GemmaModel model) throws IOException {
    if (PromptExecutionService.isRunning() || !importing.compareAndSet(false, true))
      throw new IOException("BUSY");
    try {
      if (!liteRt || !installed(model)) throw new IOException("MODEL_UNAVAILABLE");
      saveSelection(model.sha256, model.label, model.bytes);
    } finally {
      importing.set(false);
    }
  }

  private void saveSelection(String hash, String name, long size) throws IOException {
    if (!prefs
        .edit()
        .putString("sha256", hash)
        .putString("name", name)
        .putLong("bytes", size)
        .commit()) throw new IOException("STORAGE_FAILED");
  }

  void importModel(InputStream input, String name) throws Exception {
    if (PromptExecutionService.isRunning() || !importing.compareAndSet(false, true))
      throw new IOException("BUSY");
    try {
      importContents(input, name);
    } finally {
      importing.set(false);
    }
  }

  private void importContents(InputStream input, String name) throws Exception {
    directory.mkdirs();
    File temporary = new File(directory, "import-" + UUID.randomUUID() + ".part");
    MessageDigest digest = MessageDigest.getInstance("SHA-256");
    long size = 0;
    byte[] buffer = new byte[512 * 1024];
    File old = selectedFile();
    try {
      try (FileOutputStream output = new FileOutputStream(temporary)) {
        int n;
        while ((n = input.read(buffer)) != -1) {
          size += n;
          if (size > MAX_BYTES
              || new StatFs(directory.getPath()).getAvailableBytes() < n + 64L * 1024 * 1024)
            throw new IOException("RESOURCE_EXHAUSTED");
          output.write(buffer, 0, n);
          digest.update(buffer, 0, n);
        }
        output.getFD().sync();
      }
      if (!liteRt)
        try (DataInputStream check = new DataInputStream(new FileInputStream(temporary))) {
          if (size < 1024 * 1024 || check.readInt() != 0x47475546)
            throw new IOException("MODEL_INVALID");
          int version = Integer.reverseBytes(check.readInt());
          if (version < 2 || version > 3) throw new IOException("MODEL_INVALID");
        }
      StringBuilder hash = new StringBuilder();
      for (byte b : digest.digest())
        hash.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
      GemmaModel gemma = liteRt ? GemmaModel.find(hash.toString()) : null;
      if (liteRt && (gemma == null || size != gemma.bytes))
        throw new IOException("MODEL_HASH_MISMATCH");
      File destination = new File(directory, hash + (liteRt ? ".litertlm" : ".gguf"));
      if (!temporary.renameTo(destination)) throw new IOException("STORAGE_FAILED");
      String clean = name == null ? "GGUF model" : name.replaceAll("[\\p{Cntrl}]", "");
      if (clean.length() > 100) clean = clean.substring(0, 100);
      saveSelection(hash.toString(), gemma == null ? clean : gemma.label, size);
      if (!liteRt && old != null && !old.equals(destination)) old.delete();
    } finally {
      temporary.delete();
    }
  }

  void remove() {
    File selected = selectedFile();
    prefs.edit().clear().commit();
    if (selected != null) selected.delete();
  }
}
