package com.causalityflinger.agent;

import android.app.Activity;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.util.AtomicFile;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.TextView;
import android.widget.Toolbar;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

public final class ModelPickerActivity extends Activity {
  private final List<ModelInfo> models = new ArrayList<>(), filtered = new ArrayList<>();
  private EditText search, manual;
  private CheckBox vision;
  private TextView status;
  private Button refresh;
  private SettingsRepository repository;
  private boolean loading;
  private boolean cached;
  private boolean saving;
  private int loadError;
  private final ModelAdapter adapter = new ModelAdapter();

  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    setContentView(R.layout.models);
    UiSupport.insets(this);
    setActionBar((Toolbar) findViewById(R.id.toolbar));
    getActionBar().setDisplayHomeAsUpEnabled(true);
    repository = new SettingsRepository(this);
    search = findViewById(R.id.search);
    manual = findViewById(R.id.model_id);
    vision = findViewById(R.id.vision_only);
    status = findViewById(R.id.catalog_status);
    refresh = findViewById(R.id.refresh);
    ListView list = findViewById(R.id.model_list);
    list.setAdapter(adapter);
    list.setOnItemClickListener((parent, view, position, id) -> choose(filtered.get(position)));
    search.addTextChangedListener(
        new TextWatcher() {
          public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

          public void onTextChanged(CharSequence s, int start, int before, int count) {
            filter();
          }

          public void afterTextChanged(Editable e) {}
        });
    vision.setOnCheckedChangeListener((button, checked) -> filter());
    refresh.setOnClickListener(v -> load());
    findViewById(R.id.use_model)
        .setOnClickListener(
            v -> {
              String id = manual.getText().toString().trim();
              if (!ModelInfo.validId(id)) {
                manual.setError(getString(R.string.model_invalid));
                return;
              }
              ModelInfo selected = null;
              for (ModelInfo model : models)
                if (model.id.equals(id)) {
                  selected = model;
                  break;
                }
              choose(selected == null ? new ModelInfo(id, id, false, false, 0) : selected);
            });
    ModelInfo selected = repository.selectedModel();
    if (selected != null) manual.setText(selected.id);
    load();
  }

  @Override
  public boolean onNavigateUp() {
    finish();
    return true;
  }

  private void filter() {
    if (search == null) return;
    String query = search.getText().toString().trim().toLowerCase(Locale.ROOT);
    filtered.clear();
    for (ModelInfo model : models)
      if (model.matches(query, vision.isChecked())) filtered.add(model);
    adapter.notifyDataSetChanged();
    if (loading) status.setText(R.string.catalog_loading);
    else if (cached) status.setText(R.string.cached_catalog);
    else if (loadError != 0) status.setText(loadError);
    else if (filtered.isEmpty()) status.setText(R.string.catalog_empty);
    else status.setText(getString(R.string.catalog_count, filtered.size()));
  }

  private void load() {
    if (loading) return;
    loading = true;
    refresh.setEnabled(false);
    filter();
    UiSupport.IO.execute(
        () -> {
          AtomicFile cache = new AtomicFile(new File(getCacheDir(), "openrouter-models.json"));
          List<ModelInfo> result = new ArrayList<>();
          boolean usedCache = false;
          int error = 0;
          try {
            String json = new OpenRouterClient().models();
            result = ModelInfo.parseCatalog(json);
            if (result.isEmpty()) throw new org.json.JSONException("Empty model catalog");
            FileOutputStream stream = null;
            try {
              stream = cache.startWrite();
              stream.write(json.getBytes(StandardCharsets.UTF_8));
              cache.finishWrite(stream);
            } catch (Exception e) {
              if (stream != null) cache.failWrite(stream);
            } // A cache failure doesn't discard a live result.
          } catch (Exception e) {
            error =
                e instanceof OpenRouterClient.Failure
                    ? ((OpenRouterClient.Failure) e).messageRes
                    : R.string.response_error;
            try {
              if (cache.getBaseFile().length() > OpenRouterClient.MAX_RESPONSE_BYTES)
                throw new java.io.IOException("Cache size");
              result =
                  ModelInfo.parseCatalog(new String(cache.readFully(), StandardCharsets.UTF_8));
              usedCache = !result.isEmpty();
            } catch (Exception ignored) {
              /* Keep manual entry usable without a network or cache. */
            }
          }
          final List<ModelInfo> loaded = result;
          final boolean fromCache = usedCache;
          final int message = error;
          runOnUiThread(
              () -> {
                if (isFinishing() || isDestroyed()) return;
                models.clear();
                models.addAll(loaded);
                cached = fromCache;
                loadError = message;
                loading = false;
                refresh.setEnabled(true);
                filter();
              });
        });
  }

  private void choose(ModelInfo model) {
    if (saving) return;
    saving = true;
    findViewById(R.id.use_model).setEnabled(false);
    UiSupport.IO.execute(
        () -> {
          boolean success;
          try {
            repository.selectModel(model);
            success = true;
          } catch (Exception e) {
            success = false;
          }
          final boolean saved = success;
          runOnUiThread(
              () -> {
                if (isFinishing() || isDestroyed()) return;
                saving = false;
                if (saved) {
                  setResult(RESULT_OK);
                  finish();
                } else {
                  findViewById(R.id.use_model).setEnabled(true);
                  manual.setError(getString(R.string.storage_error));
                }
              });
        });
  }

  private final class ModelAdapter extends BaseAdapter {
    public int getCount() {
      return filtered.size();
    }

    public ModelInfo getItem(int p) {
      return filtered.get(p);
    }

    public long getItemId(int p) {
      return p;
    }

    public View getView(int position, View view, ViewGroup parent) {
      if (view == null)
        view =
            LayoutInflater.from(ModelPickerActivity.this)
                .inflate(R.layout.model_row, parent, false);
      ModelInfo model = getItem(position);
      ModelInfo selected = repository.selectedModel();
      ((TextView) view.findViewById(R.id.model_name)).setText(model.name);
      ((TextView) view.findViewById(R.id.model_slug)).setText(model.id);
      ((TextView) view.findViewById(R.id.model_capabilities))
          .setText(
              UiSupport.modelDetail(ModelPickerActivity.this, model)
                  + (selected != null && model.id.equals(selected.id)
                      ? " · " + getString(R.string.selected)
                      : ""));
      return view;
    }
  }
}
