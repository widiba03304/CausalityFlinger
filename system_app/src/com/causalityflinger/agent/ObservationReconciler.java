package com.causalityflinger.agent;

import com.causalityflinger.bridge.api.*;
import java.io.IOException;
import java.util.*;
import org.json.*;

/** Rebind slow local decisions only if the entire bounded semantic observation is unchanged. */
final class ObservationReconciler {
  private static String fingerprint(UiObservation observation) throws Exception {
    if (observation == null
        || observation.foreground == null
        || observation.elements == null
        || !"COHERENT".equals(observation.consistency)) throw new IOException("STALE_OBSERVATION");
    ForegroundState f = observation.foreground;
    JSONArray nodes = new JSONArray();
    Map<String, Integer> indexes = new HashMap<>();
    for (int i = 0; i < observation.elements.length; i++)
      indexes.put(observation.elements[i].elementId, i);
    for (UiElement e : observation.elements) {
      Integer parent = indexes.get(e.parentId);
      nodes.put(
          new JSONArray(
              Arrays.asList(
                  parent == null ? -1 : parent,
                  e.packageName,
                  e.className,
                  e.text,
                  e.contentDescription,
                  e.resourceId,
                  e.left,
                  e.top,
                  e.right,
                  e.bottom,
                  e.visible,
                  e.enabled,
                  e.clickable,
                  e.longClickable,
                  e.editable,
                  e.scrollable,
                  e.selected,
                  e.checked,
                  e.password,
                  Arrays.toString(e.actions))));
    }
    return new JSONArray(
            Arrays.asList(
                f.packageName,
                f.uid,
                f.taskId,
                f.userId,
                f.bootCount,
                f.displayId,
                f.width,
                f.height,
                f.rotation,
                observation.windowId,
                observation.truncated,
                nodes))
        .toString();
  }

  static String rebind(UiObservation source, UiObservation current, String selectedId)
      throws Exception {
    if (!fingerprint(source).equals(fingerprint(current)))
      throw new IOException("STALE_OBSERVATION");
    if (selectedId.isEmpty()) return "";
    for (int i = 0; i < source.elements.length; i++)
      if (selectedId.equals(source.elements[i].elementId)) return current.elements[i].elementId;
    throw new IOException("STALE_ELEMENT");
  }

  static boolean sameScreen(UiObservation source, UiObservation current) throws Exception {
    return fingerprint(source).equals(fingerprint(current));
  }
}
