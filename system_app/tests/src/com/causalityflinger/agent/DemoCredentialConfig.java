package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.content.Context;
import android.os.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;

/** Platform-signed development instrumentation; credentials never appear in results or logs. */
public final class DemoCredentialConfig extends Instrumentation {
  private String mode, model;
  private int proxy;

  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    mode = args.getString("mode", "");
    model = args.getString("model", "openai/gpt-4.1-mini");
    proxy = Integer.parseInt(args.getString("proxy_port", "18888"));
    start();
  }

  static ProxySelector proxyForDemo(int port) {
    if (port < 1024 || port > 65535) throw new IllegalArgumentException("Invalid demo proxy");
    ProxySelector prior = ProxySelector.getDefault();
    ProxySelector.setDefault(
        new ProxySelector() {
          public List<Proxy> select(URI uri) {
            return Collections.singletonList(
                "openrouter.ai".equals(uri.getHost())
                    ? new Proxy(Proxy.Type.HTTP, new InetSocketAddress("127.0.0.1", port))
                    : Proxy.NO_PROXY);
          }

          public void connectFailed(URI uri, SocketAddress address, IOException failure) {}
        });
    return prior;
  }

  @Override
  public void onStart() {
    Bundle result = new Bundle();
    Context context = getTargetContext();
    File file = new File(context.getCacheDir(), "demo-credential-transfer");
    ProxySelector prior = null;
    try {
      SettingsRepository settings = new SettingsRepository(context);
      if ("export_emulator".equals(mode)) {
        if (!Arrays.asList("ranchu", "goldfish").contains(Build.HARDWARE))
          throw new IOException("Emulator-only transfer");
        String key = settings.readKey();
        if (!SettingsRepository.validKey(key))
          throw new IOException("Saved credential unavailable");
        try (FileOutputStream out = new FileOutputStream(file)) {
          out.write(key.getBytes(StandardCharsets.US_ASCII));
        }
        file.setReadable(false, false);
        file.setWritable(false, false);
        file.setReadable(true, true);
        file.setWritable(true, true);
      } else if ("import_phone".equals(mode)) {
        byte[] bytes = Files.readAllBytes(file.toPath());
        String key;
        try {
          if (bytes.length > 512) throw new IOException("Credential size");
          key = new String(bytes, StandardCharsets.US_ASCII).trim();
        } finally {
          Arrays.fill(bytes, (byte) 0);
          file.delete();
        }
        if (!SettingsRepository.validKey(key)) throw new IOException("Invalid credential");
        prior = proxyForDemo(proxy);
        new OpenRouterClient().checkKey(key);
        ModelInfo selected = null;
        for (ModelInfo candidate : ModelInfo.parseCatalog(new OpenRouterClient().models()))
          if (model.equals(candidate.id)) selected = candidate;
        if (selected == null || !selected.capabilitiesKnown || !selected.supportsImages)
          throw new IOException("Vision model unavailable");
        settings.saveKey(key);
        settings.selectModel(selected);
        result.putString("model", selected.id);
      } else throw new IOException("Unsupported mode");
      result.putString("status", "passed");
    } catch (Exception error) {
      file.delete();
      result.putString("status", "failed");
      result.putString("error_type", error.getClass().getSimpleName());
    } finally {
      if (prior != null) ProxySelector.setDefault(prior);
    }
    finish(android.app.Activity.RESULT_OK, result);
  }
}
