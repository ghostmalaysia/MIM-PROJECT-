import { createClient } from "npm:@supabase/supabase-js@2";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" }
  });
}

function firstKey(raw: string | undefined): string {
  if (!raw) return "";
  const value = raw.trim();
  if (!value) return "";
  if (value.startsWith("{") || value.startsWith("[")) {
    try {
      const parsed = JSON.parse(value);
      if (Array.isArray(parsed)) {
        for (const item of parsed) {
          if (typeof item === "string" && item) return item;
          if (item && typeof item === "object") {
            const found = Object.values(item).find(entry => typeof entry === "string" && entry);
            if (found) return found as string;
          }
        }
      } else if (parsed && typeof parsed === "object") {
        const names = ["default", "publishable", "anon", "secret", "service_role"];
        for (const name of names) {
          const found = (parsed as Record<string, unknown>)[name];
          if (typeof found === "string" && found) return found;
        }
        const found = Object.values(parsed).find(entry => typeof entry === "string" && entry);
        if (found) return found as string;
      } else if (typeof parsed === "string" && parsed) {
        return parsed;
      }
    } catch {}
  }
  return value.split(/[\s,]+/).find(Boolean) || "";
}

Deno.serve(async (req) => {
  const authHeader = req.headers.get("Authorization");
  if (!authHeader) return json({ error: "missing authorization" }, 401);

  const url = Deno.env.get("SUPABASE_URL");
  const anon = firstKey(Deno.env.get("SUPABASE_PUBLISHABLE_KEYS")) || Deno.env.get("SUPABASE_ANON_KEY");
  const service = firstKey(Deno.env.get("SUPABASE_SECRET_KEYS")) || Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !anon || !service) return json({ error: "missing env" }, 500);

  const caller = createClient(url, anon, {
    global: { headers: { Authorization: authHeader } }
  });
  const { data: auth, error: authError } = await caller.auth.getUser();
  if (authError || !auth.user) return json({ error: "invalid user" }, 401);

  const { data: profile } = await caller
    .from("mim_profiles")
    .select("role")
    .eq("id", auth.user.id)
    .maybeSingle();
  if (profile?.role !== "admin") return json({ error: "admin sahaja" }, 403);

  const day = new URL(req.url).searchParams.get("day") || new Date().toISOString().slice(0, 10);
  const admin = createClient(url, service, {
    auth: { autoRefreshToken: false, persistSession: false }
  });
  const { data, error } = await admin.rpc("mim_auto_checkout", { p_day: day });
  if (error) return json({ error: error.message }, 400);

  return json({ changed: data });
});
