package com.causalityflinger.bridge;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import com.causalityflinger.bridge.api.ActionResult;
import org.json.JSONObject;

/** Own-UID durable reservation; a crashed DISPATCHING action is never replayed. */
final class ActionLedger extends SQLiteOpenHelper {
  ActionLedger(Context context) {
    super(context, "bridge-ledger.db", null, 1);
  }

  public void onConfigure(SQLiteDatabase db) {
    db.execSQL("PRAGMA synchronous=FULL");
  }

  public void onCreate(SQLiteDatabase db) {
    db.execSQL(
        "CREATE TABLE sessions (id TEXT PRIMARY KEY, owner INTEGER, policy TEXT, packages TEXT,"
            + " boot INTEGER, expiry INTEGER, state TEXT)");
    db.execSQL(
        "CREATE TABLE actions (id TEXT PRIMARY KEY, session TEXT, owner INTEGER, payload TEXT,"
            + " state TEXT, result TEXT)");
  }

  public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
    throw new IllegalStateException("Unsupported ledger upgrade");
  }

  synchronized void recover() {
    SQLiteDatabase db = getWritableDatabase();
    // Preserve dispatchState/event counts in the JSON. State below wins on read.
    db.execSQL(
        "UPDATE actions SET state='EXECUTION_UNKNOWN' WHERE state IN ('DISPATCHING','DISPATCHED')");
    db.execSQL("UPDATE actions SET state='REJECTED' WHERE state='ACCEPTED'");
  }

  synchronized void session(
      String id, int uid, String policy, String packages, int boot, long expiry) {
    ContentValues v = new ContentValues();
    v.put("id", id);
    v.put("owner", uid);
    v.put("policy", policy);
    v.put("packages", packages);
    v.put("boot", boot);
    v.put("expiry", expiry);
    v.put("state", "OPEN");
    getWritableDatabase().insertOrThrow("sessions", null, v);
  }

  synchronized JSONObject session(String id, int uid) throws Exception {
    try (Cursor c =
        getReadableDatabase()
            .rawQuery(
                "SELECT * FROM sessions WHERE id=? AND owner=?",
                new String[] {id, Integer.toString(uid)})) {
      if (!c.moveToFirst()) return null;
      JSONObject o = new JSONObject();
      for (String k : new String[] {"id", "policy", "packages", "state"})
        o.put(k, c.getString(c.getColumnIndexOrThrow(k)));
      o.put("boot", c.getInt(c.getColumnIndexOrThrow("boot")));
      o.put("expiry", c.getLong(c.getColumnIndexOrThrow("expiry")));
      return o;
    }
  }

  synchronized boolean anyOpenSession(long now, int boot, String except) {
    try (Cursor c =
        getReadableDatabase()
            .rawQuery(
                "SELECT id FROM sessions WHERE state='OPEN' AND boot=? AND expiry>? AND id!=? LIMIT"
                    + " 1",
                new String[] {Integer.toString(boot), Long.toString(now), except})) {
      return c.moveToFirst();
    }
  }

  synchronized void closeSession(String id, int uid) {
    ContentValues v = new ContentValues();
    v.put("state", "CLOSED");
    getWritableDatabase()
        .update("sessions", v, "id=? AND owner=?", new String[] {id, Integer.toString(uid)});
  }

  synchronized String payload(String id) {
    try (Cursor c =
        getReadableDatabase()
            .rawQuery("SELECT payload FROM actions WHERE id=?", new String[] {id})) {
      return c.moveToFirst() ? c.getString(0) : null;
    }
  }

  synchronized void reserve(int uid, String payload, ActionResult result) throws Exception {
    ContentValues v = new ContentValues();
    v.put("id", result.actionId);
    v.put("session", result.sessionId);
    v.put("owner", uid);
    v.put("payload", payload);
    v.put("state", result.state);
    v.put("result", encode(result));
    getWritableDatabase().insertOrThrow("actions", null, v);
  }

  synchronized void update(ActionResult result) throws Exception {
    ContentValues v = new ContentValues();
    v.put("state", result.state);
    v.put("result", encode(result));
    if (getWritableDatabase()
            .update(
                "actions",
                v,
                "id=? AND session=?",
                new String[] {result.actionId, result.sessionId})
        != 1) throw new IllegalStateException("Missing action reservation");
  }

  synchronized ActionResult get(String session, String id, int uid) throws Exception {
    try (Cursor c =
        getReadableDatabase()
            .rawQuery(
                "SELECT state,result FROM actions WHERE id=? AND session=? AND owner=?",
                new String[] {id, session, Integer.toString(uid)})) {
      if (!c.moveToFirst()) return null;
      JSONObject o = new JSONObject(c.getString(1));
      ActionResult r = new ActionResult();
      r.requestId = o.getString("requestId");
      r.sessionId = session;
      r.actionId = id;
      r.state = c.getString(0);
      r.dispatchState = o.getString("dispatchState");
      r.errorCode = o.getString("errorCode");
      r.injectedEvents = o.getInt("injectedEvents");
      r.startedMonotonicNs = o.getLong("startedMonotonicNs");
      r.endedMonotonicNs = o.getLong("endedMonotonicNs");
      r.observationId = o.optString("observationId", "");
      r.elementId = o.optString("elementId", "");
      r.elementResolved = o.optBoolean("elementResolved", false);
      r.resolvedX = (float) o.optDouble("resolvedX", 0);
      r.resolvedY = (float) o.optDouble("resolvedY", 0);
      if ("EXECUTION_UNKNOWN".equals(r.state)) {
        r.dispatchState = "UNKNOWN";
        r.errorCode = "EXECUTION_UNKNOWN";
      }
      if ("REJECTED".equals(r.state) && "ACCEPTED".equals(o.getString("state")))
        r.errorCode = "UNAVAILABLE";
      return r;
    }
  }

  private static String encode(ActionResult r) throws Exception {
    return new JSONObject()
        .put("requestId", r.requestId)
        .put("state", r.state)
        .put("dispatchState", r.dispatchState)
        .put("errorCode", r.errorCode)
        .put("injectedEvents", r.injectedEvents)
        .put("startedMonotonicNs", r.startedMonotonicNs)
        .put("endedMonotonicNs", r.endedMonotonicNs)
        .put("observationId", r.observationId == null ? "" : r.observationId)
        .put("elementId", r.elementId == null ? "" : r.elementId)
        .put("elementResolved", r.elementResolved)
        .put("resolvedX", r.resolvedX)
        .put("resolvedY", r.resolvedY)
        .toString();
  }
}
