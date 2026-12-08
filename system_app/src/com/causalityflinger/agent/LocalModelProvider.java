package com.causalityflinger.agent;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.*;
import java.io.FileNotFoundException;

/** Supplies only the reviewed model, read-only, to the separate inference UID during startup. */
public final class LocalModelProvider extends ContentProvider {
  static final Uri GEMMA = Uri.parse("content://com.causalityflinger.agent.localmodel/gemma4");
  static final String SELECTED = "selected";

  @Override
  public boolean onCreate() {
    return true;
  }

  private void enforceInferenceCaller() {
    try {
      if (Binder.getCallingUid()
          != getContext()
              .getPackageManager()
              .getApplicationInfo("com.causalityflinger.inference", 0)
              .uid) throw new SecurityException("Inference-only model access");
    } catch (android.content.pm.PackageManager.NameNotFoundException missing) {
      throw new SecurityException("Inference package missing");
    }
  }

  @Override
  public Bundle call(String method, String arg, Bundle extras) {
    enforceInferenceCaller();
    if (!SELECTED.equals(method)) throw new UnsupportedOperationException();
    LocalModelRepository models = new LocalModelRepository(getContext(), true);
    Bundle result = new Bundle();
    result.putString("sha256", models.identity());
    return result;
  }

  @Override
  public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
    enforceInferenceCaller();
    GemmaModel model = GemmaModel.find(uri.getLastPathSegment());
    if (model == null
        || !Uri.withAppendedPath(GEMMA, model.sha256).equals(uri)
        || !"r".equals(mode)) throw new FileNotFoundException("Read-only pinned model");
    LocalModelRepository models = new LocalModelRepository(getContext(), true);
    java.io.File file = models.selectedFile();
    if (file == null
        || !file.getName().equals(model.sha256 + ".litertlm")
        || file.length() != model.bytes) throw new FileNotFoundException("MODEL_UNAVAILABLE");
    return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY);
  }

  @Override
  public String getType(Uri uri) {
    return "application/octet-stream";
  }

  @Override
  public Cursor query(Uri uri, String[] projection, String selection, String[] args, String order) {
    throw new UnsupportedOperationException();
  }

  @Override
  public Uri insert(Uri uri, ContentValues values) {
    throw new UnsupportedOperationException();
  }

  @Override
  public int delete(Uri uri, String selection, String[] args) {
    throw new UnsupportedOperationException();
  }

  @Override
  public int update(Uri uri, ContentValues values, String selection, String[] args) {
    throw new UnsupportedOperationException();
  }
}
