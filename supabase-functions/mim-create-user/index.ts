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

  const body = await req.json().catch(() => ({}));
  const email = String(body.email || "").trim().toLowerCase();
  const password = String(body.password || "");
  const role = ["admin", "worker"].includes(body.role) ? body.role : "worker";
  const personId = body.personId ? Number(body.personId) : null;
  if (!email || password.length < 8) return json({ error: "email/password tidak sah" }, 400);

  const admin = createClient(url, service, {
    auth: { autoRefreshToken: false, persistSession: false }
  });

  if (personId) {
    const { data: person, error: personError } = await admin
      .from("mim_people")
      .select("id")
      .eq("id", personId)
      .maybeSingle();
    if (personError || !person) return json({ error: "person_id tidak wujud" }, 400);
  }

  const { data: created, error: createError } = await admin.auth.admin.createUser({
    email,
    password,
    email_confirm: true
  });
  if (createError) return json({ error: createError.message }, 400);

  const username = email.split("@")[0].replace(/[^a-z0-9._-]/g, "").slice(0, 60);
  const { error: profileError } = await admin.from("mim_profiles").insert({
    id: created.user.id,
    username,
    role,
    person_id: personId
  });
  if (profileError) {
    await admin.auth.admin.deleteUser(created.user.id);
    return json({ error: profileError.message }, 400);
  }

  return json({ message: "Akaun dicipta", id: created.user.id });
});
