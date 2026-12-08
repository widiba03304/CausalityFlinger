package com.causalityflinger.agent;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.text.method.HideReturnsTransformationMethod;
import android.text.method.PasswordTransformationMethod;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.TextView;

public final class SettingsActivity extends Activity {
  private SettingsRepository repository;
  private EditText key;
  private CheckBox show;
  private TextView status;
  private Button save, remove, check;
  private boolean busy;
  private boolean keyPresent;
  private boolean importing;

  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    setContentView(R.layout.settings);
    UiSupport.insets(this);
    repository = new SettingsRepository(this);
    key = findViewById(R.id.api_key);
    show = findViewById(R.id.show_key);
    status = findViewById(R.id.key_status);
    save = findViewById(R.id.save_key);
    remove = findViewById(R.id.remove_key);
    check = findViewById(R.id.check_key);
    key.addTextChangedListener(
        new TextWatcher() {
          public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

          public void onTextChanged(CharSequence s, int start, int before, int count) {
            save.setEnabled(!busy && s.length() > 0);
            if (s.length() > 0) getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
            else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
          }

          public void afterTextChanged(Editable text) {}
        });
    show.setOnCheckedChangeListener(
        (button, visible) -> {
          key.setTransformationMethod(
              visible
                  ? HideReturnsTransformationMethod.getInstance()
                  : PasswordTransformationMethod.getInstance());
          key.setSelection(key.length());
        });
    save.setOnClickListener(v -> saveKey());
    remove.setOnClickListener(
        v ->
            runKeyOperation(
                () -> {
                  repository.removeKey();
                  return R.string.key_removed;
                }));
    check.setOnClickListener(
        v -> {
          status.setText(R.string.key_checking);
          runKeyOperation(
              () -> {
                new OpenRouterClient().checkKey(repository.readKey());
                return R.string.key_valid;
              });
        });
    findViewById(R.id.choose_model)
        .setOnClickListener(v -> startActivity(new Intent(this, ModelPickerActivity.class)));
    android.widget.RadioGroup backend = findViewById(R.id.backend_choice);
    backend.check(
        "litert_lm".equals(repository.backend())
            ? R.id.backend_litert
            : "llama_cpp".equals(repository.backend()) ? R.id.backend_local : R.id.backend_cloud);
    backend.setOnCheckedChangeListener(
        (group, id) -> {
          try {
            repository.selectBackend(
                id == R.id.backend_litert
                    ? "litert_lm"
                    : id == R.id.backend_local ? "llama_cpp" : "openrouter");
            LiteRtService.startIfSelected(this);
            refreshBackend();
          } catch (Exception failure) {
            status.setText(R.string.storage_error);
          }
        });
    findViewById(R.id.import_local_model)
        .setOnClickListener(
            v -> {
              if (!importing)
                startActivityForResult(
                    new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .setType("*/*")
                        .addCategory(Intent.CATEGORY_OPENABLE),
                    70);
            });
    findViewById(R.id.choose_litert_model).setOnClickListener(v -> chooseGemma());
    findViewById(R.id.remove_local_model)
        .setOnClickListener(
            v -> {
              if (!PromptExecutionService.isRunning()) {
                boolean litert = "litert_lm".equals(repository.backend());
                new LocalModelRepository(this, litert).remove();
                if (litert) stopService(LiteRtService.bindingIntent(this));
                refreshBackend();
              }
            });
    refreshBackend();
    setBusy(false);
  }

  @Override
  protected void onResume() {
    super.onResume();
    refreshModel();
    refreshBackend();
    LiteRtService.startIfSelected(this);
    if (!busy)
      runKeyOperation(
          () -> {
            if (!repository.hasKey()) return R.string.key_absent;
            try {
              return repository.readKey() == null ? R.string.key_absent : R.string.key_present;
            } catch (Exception e) {
              return R.string.key_unreadable;
            }
          });
  }

  private void refreshBackend() {
    boolean litert = "litert_lm".equals(repository.backend());
    boolean local = litert || "llama_cpp".equals(repository.backend());
    findViewById(R.id.cloud_settings)
        .setVisibility(local ? android.view.View.GONE : android.view.View.VISIBLE);
    findViewById(R.id.local_settings)
        .setVisibility(local ? android.view.View.VISIBLE : android.view.View.GONE);
    LocalModelRepository models = new LocalModelRepository(this, litert);
    ((TextView) findViewById(R.id.local_scope))
        .setText(litert ? R.string.litert_scope : R.string.local_scope);
    ((TextView) findViewById(R.id.import_local_model))
        .setText(litert ? R.string.import_litert_model : R.string.import_local_model);
    ((TextView) findViewById(R.id.local_model_name))
        .setText(
            importing
                ? getString(R.string.local_importing)
                : models.ready() ? models.name() : getString(R.string.local_model_empty));
    android.view.View choose = findViewById(R.id.choose_litert_model);
    choose.setVisibility(litert ? android.view.View.VISIBLE : android.view.View.GONE);
    choose.setEnabled(
        litert
            && !importing
            && !PromptExecutionService.isRunning()
            && !models.installedGemmaModels().isEmpty());
    findViewById(R.id.import_local_model)
        .setEnabled(!importing && !PromptExecutionService.isRunning());
    findViewById(R.id.remove_local_model)
        .setEnabled(!importing && models.ready() && !PromptExecutionService.isRunning());
  }

  private void chooseGemma() {
    if (importing || PromptExecutionService.isRunning()) return;
    LocalModelRepository repository = new LocalModelRepository(this, true);
    java.util.List<GemmaModel> models = repository.installedGemmaModels();
    String[] labels = new String[models.size()];
    int selected = -1;
    for (int i = 0; i < models.size(); i++) {
      GemmaModel model = models.get(i);
      labels[i] = model.label;
      if (model.sha256.equals(repository.identity())) selected = i;
    }
    new android.app.AlertDialog.Builder(this)
        .setTitle(R.string.choose_litert_model)
        .setSingleChoiceItems(
            labels,
            selected,
            (dialog, which) -> {
              dialog.dismiss();
              try {
                repository.selectGemma(models.get(which));
                LiteRtService.startIfSelected(this);
                refreshBackend();
              } catch (java.io.IOException error) {
                ((TextView) findViewById(R.id.local_model_name)).setText(R.string.storage_error);
              }
            })
        .setNegativeButton(android.R.string.cancel, null)
        .show();
  }

  @Override
  protected void onActivityResult(int request, int result, Intent data) {
    super.onActivityResult(request, result, data);
    if (request != 70 || result != RESULT_OK || data == null || data.getData() == null) return;
    if (PromptExecutionService.isRunning() || importing) return;
    android.net.Uri uri = data.getData();
    LocalModelRepository destination =
        new LocalModelRepository(this, "litert_lm".equals(repository.backend()));
    importing = true;
    refreshBackend();
    UiSupport.IO.execute(
        () -> {
          boolean success = false;
          try (java.io.InputStream input = getContentResolver().openInputStream(uri)) {
            String name = "GGUF model";
            try (android.database.Cursor cursor =
                getContentResolver()
                    .query(
                        uri,
                        new String[] {android.provider.OpenableColumns.DISPLAY_NAME},
                        null,
                        null,
                        null)) {
              if (cursor != null && cursor.moveToFirst()) name = cursor.getString(0);
            }
            destination.importModel(input, name);
            success = true;
          } catch (Exception ignored) {
          }
          final boolean imported = success;
          runOnUiThread(
              () -> {
                importing = false;
                if (imported) LiteRtService.startIfSelected(this);
                if (isDestroyed() || isFinishing()) return;
                refreshBackend();
                if (!imported)
                  ((TextView) findViewById(R.id.local_model_name))
                      .setText(R.string.local_import_failed);
              });
        });
  }

  private void refreshModel() {
    ModelInfo model = repository.selectedModel();
    ((TextView) findViewById(R.id.selected_model))
        .setText(model == null ? getString(R.string.model_unset) : model.name);
    ((TextView) findViewById(R.id.model_detail))
        .setText(
            model == null
                ? getString(R.string.model_hint)
                : model.id + "\n" + UiSupport.modelDetail(this, model));
  }

  private void saveKey() {
    final String value = key.getText().toString();
    if (!SettingsRepository.validKey(value)) {
      key.setError(getString(R.string.key_invalid));
      return;
    }
    key.setText("");
    show.setChecked(false);
    runKeyOperation(
        () -> {
          repository.saveKey(value);
          return R.string.key_present;
        });
  }

  interface KeyOperation {
    int run() throws Exception;
  }

  private void runKeyOperation(KeyOperation operation) {
    setBusy(true);
    UiSupport.IO.execute(
        () -> {
          int message;
          try {
            message = operation.run();
          } catch (OpenRouterClient.Failure e) {
            message = e.messageRes;
          } catch (Exception e) {
            message = R.string.storage_error;
          }
          boolean present = repository.hasKey();
          final int result = message;
          runOnUiThread(
              () -> {
                if (isFinishing() || isDestroyed()) return;
                keyPresent = present;
                status.setText(result);
                key.setHint(present ? R.string.key_saved_hint : R.string.key_hint);
                setBusy(false);
              });
        });
  }

  private void setBusy(boolean value) {
    busy = value;
    key.setEnabled(!value);
    show.setEnabled(!value);
    save.setEnabled(!value && key.length() > 0);
    remove.setEnabled(!value && keyPresent);
    check.setEnabled(!value && keyPresent);
  }

  @Override
  protected void onPause() {
    super.onPause();
    key.setText("");
    show.setChecked(false);
  }
}
