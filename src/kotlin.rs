//! Kotlin for a library: classes for Android and other Java machines, and the C functions that they reach Codi through.
use crate::ast::*;
use crate::lexer::*;
use crate::library::*;
use std::fmt::Write;

/// Words that Kotlin only takes as a name between back-ticks.
const HARD: &[&str] = &["as", "break", "class", "continue", "do", "else", "false", "for", "fun", "if", "in", "interface", "is", "null", "object", "package", "return", "super", "this", "throw", "true", "try", "typealias", "typeof", "val", "var", "when", "while"];
/// Words that can't be part of a package name, because Java has to accept it too.
const JAVA: &[&str] = &["abstract", "assert", "boolean", "byte", "case", "catch", "char", "const", "default", "double", "enum", "extends", "final", "finally", "float", "goto", "implements", "import", "instanceof", "int", "long", "native", "new", "private", "protected", "public", "short", "static", "strictfp", "switch", "synchronized", "throws", "transient", "void", "volatile"];
/// What every object on a Java machine already has. The system itself calls `finalize`.
const EVERY: &[&str] = &["close", "finalize", "getClass", "hashCode", "notify", "notifyAll", "wait"];

pub fn check_package(p: &str) -> Result<(), String> {
    let part = |s: &str| s.starts_with(|c: char| c.is_ascii_alphabetic()) && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') && !HARD.contains(&s) && !JAVA.contains(&s);
    if p.split('.').all(part) { Ok(()) } else { Err(format!("`{p}` can't be the name of a Kotlin package")) }
}
fn name(s: &str) -> String { if HARD.contains(&s) || s.chars().all(|c| c == '_') { format!("`{s}`") } else { s.into() } }
/// A name as the Java machine looks for it in C.
fn jni(s: &str) -> String { s.replace('_', "_1").replace('.', "_") }

/// NAME.kt and the C behind it.
pub fn write(m: &Module, lib: &str, pack: &str, all: &[Export], g: &Groups, /* It needs encryption. */ safe: bool) -> Res<(String, String)> {
    let main = g.main(lib); let native = format!("{main}Native"); let safety = format!("{main}Safety"); let ver = env!("CARGO_PKG_VERSION");
    for t in ["CodiException", &native, &safety] { if g.types.contains_key(t) { return hint(Pos { file: 0, line: 1, col: 1 }, format!("the type {t} has a name that the Kotlin file needs for itself"), "rename it"); } }
    // A type of the library's own may be called `String`, and then Kotlin's has to be named in full.
    let kt = |t: &str| if g.types.contains_key(t) { format!("kotlin.{t}") } else { t.into() };
    let ty = |p: &Pass| match p { Pass::Int => kt("Long"), Pass::Float => kt("Double"), Pass::Bool => kt("Boolean"), Pass::Text => kt("String"), Pass::Handle(t, _) => class(t) };
    let raw = |p: &Pass, out: bool| match p { Pass::Int | Pass::Handle(..) => "kotlin.Long", Pass::Float => "kotlin.Double", Pass::Bool => "kotlin.Boolean", Pass::Text => if out { "kotlin.ByteArray?" } else { "kotlin.ByteArray" } };
    let (mut outside, mut c) = (String::new(), format!("{}", include_str!("../runtime/codi_jni.h")));
    let java = format!("Java_{}_{}_", jni(pack), jni(&native));
    let one = |e: &Export, method: bool, pad: &str| -> Res<String> {
        let own = g.last(e); let text_out = matches!(e.ret, Some(Pass::Text)); let shows = own == "toString" && e.params.len() == method as usize;
        if EVERY.contains(&own.as_str()) || shows && !text_out { let pos = m.prog.funcs.iter().find(|f| f.name == e.own).map_or(Pos { file: 0, line: 1, col: 1 }, |f| f.pos); return hint(pos, format!("`{}` would be `{own}` in Kotlin, which every object already has", e.own), "rename it"); }
        let ps: Vec<String> = param_names(e, &["kotlin"]).into_iter().map(|n| name(&n)).collect(); let skip = method as usize;
        let mut give: Vec<String> = e.params.iter().zip(&ps).enumerate().map(|(i, ((_, p, _), n))| match p { Pass::Text => format!("{native}.bytes({n})"), Pass::Handle(t, _) => if method && i == 0 { format!("{native}.at(held, \"{}\")", class(t)) } else { format!("{native}.at({n}.held, \"{}\")", class(t)) }, _ => n.clone() }).collect(); give.push(format!("{native}.why"));
        let call = format!("{native}.done({native}.c_{}({}))", e.name, give.join(", "));
        let body = match &e.ret { Some(Pass::Text) => format!("{native}.text({call})"), Some(Pass::Handle(t, _)) => format!("{}({native}.Made({call}))", class(t)), _ => call };
        let list = e.params[skip..].iter().zip(&ps[skip..]).map(|((_, p, _), n)| format!("{n}: {}", ty(p))).collect::<Vec<_>>().join(", ");
        Ok(format!("{pad}/** `{}` */\n{pad}{}fun {}({list}): {} = kotlin.synchronized({native}) {{ {body} }}\n", e.text.replace("*/", "* /"), if shows { "override " } else { "public " }, name(&own), e.ret.as_ref().map_or(kt("Unit"), |r| ty(r))))
    };
    let mut o = format!("// {main}.kt - written by Codi {ver}. Do not edit.\npackage {pack}\n\n/** A failure that Codi code reported, or (with `stopped`) a mistake that it ran into, such as an overflow. */\npublic class CodiException internal constructor(message: {}, public val stopped: {}) : java.lang.RuntimeException(message)\n", kt("String"), kt("Boolean"));
    if !g.free.is_empty() { let _ = write!(o, "\n/** The functions of {lib}. Calls take turns, so keep long ones away from the thread that draws the screen. */\npublic object {main} {{\n"); for i in &g.free { o += &one(&all[*i], false, "    ")?; } o += "}\n"; }
    for (k, (t, n)) in g.types.iter().enumerate() {
        let _ = write!(o, "\n/** Lives in Codi's memory. Close it when done; if you forget, it is released some time after the last use. */\npublic class {t} internal constructor(made: {}) : java.lang.AutoCloseable {{\n    internal val held: {} = {native}.hold(this, made, {k})\n", kt("Any"), kt("Any"));
        for i in g.methods.get(t).into_iter().flatten() { o += &one(&all[*i], true, "    ")?; }
        let _ = write!(o, "    /** Gives the memory back. Closing twice does no harm. */\n    override fun close(): {} = kotlin.synchronized({native}) {{ {native}.release(held) }}\n", kt("Unit"));
        if let Some(is) = g.made.get(t) { o += "\n    public companion object {\n"; for i in is { o += &one(&all[*i], false, "        ")?; } o += "    }\n"; }
        o += "}\n"; let _ = writeln!(outside, "    @kotlin.jvm.JvmStatic external fun c_{n}_free(at: kotlin.Long)");
        let _ = writeln!(c, "CT_EXPORT void {java}c_1{}_1free(ct_jvm *env, void *me, int64_t p) {{ (void)env; (void)me; {lib}_{n}_free(({lib}_{n} *)(uintptr_t)p); }}", jni(n));
    }
    // Both files say what they were made from, so that an old one next to a new one is noticed before anything is called.
    let mut stamp = 0xcbf29ce484222325u64;
    for e in all {
        for b in format!("{ver} {} {}\n", e.name, e.text).bytes() { stamp = (stamp ^ b as u64).wrapping_mul(0x100000001b3); }
        let _ = writeln!(outside, "    @kotlin.jvm.JvmStatic external fun c_{}({}why: kotlin.Array<kotlin.ByteArray?>){}", e.name, e.params.iter().enumerate().map(|(i, p)| format!("p{i}: {}, ", raw(&p.1, false))).collect::<String>(), e.ret.as_ref().map_or(String::new(), |r| format!(": {}", raw(r, true))));
        let ct = |p: &Pass| match p { Pass::Int | Pass::Handle(..) => "int64_t", Pass::Float => "double", Pass::Bool => "uint8_t", Pass::Text => "void *" };
        let (ps, ret) = (e.params.iter().enumerate().map(|(i, p)| format!("{} p{i}, ", ct(&p.1))).collect::<String>(), e.ret.as_ref().map_or("void", |r| ct(r)));
        let texts: Vec<usize> = (0..e.params.len()).filter(|i| matches!(e.params[*i].1, Pass::Text)).collect();
        let mut args: Vec<String> = e.params.iter().enumerate().map(|(i, p)| match &p.1 { Pass::Text => format!("t{i}"), Pass::Handle(_, n) => format!("({lib}_{n} *)(uintptr_t)p{i}"), _ => format!("p{i}") }).collect();
        let (hold, back) = match &e.ret { None => (String::new(), ""), Some(Pass::Text) => ("  codi_text r = { 0 };\n".into(), "ct_jni_out(env, &r, why)"), Some(Pass::Handle(_, n)) => (format!("  {lib}_{n} *r = 0;\n"), "(int64_t)(uintptr_t)r"), Some(Pass::Bool) => ("  bool r = 0;\n".into(), "r"), Some(p) => (format!("  {} r = 0;\n", ct(p)), "r") };
        if e.ret.is_some() { args.push("&r".into()); } args.push("&error".into());
        let ins: String = texts.iter().map(|i| format!("  codi_text t{i} = ct_jni_in(env, p{i});\n")).collect(); let frees: String = texts.iter().map(|i| format!("  ct_jni_drop(t{i});\n")).collect();
        let room = if texts.is_empty() { String::new() } else { format!("{} ? ct_jni_full(&error) : ", texts.iter().map(|i| format!("t{i}.len < 0")).collect::<Vec<_>>().join(" || ")) };
        let _ = writeln!(c, "CT_EXPORT {ret} {java}c_1{}(ct_jvm *env, void *me, {ps}void *why) {{\n  (void)me; codi_text error = {{ 0 }};\n{hold}{ins}  int code = {room}{lib}_{}({});\n{frees}  if (code) {{ ct_jni_why(env, why, code, &error); return{}; }}\n  {}\n}}", jni(&e.name), e.name, args.join(", "), if e.ret.is_some() { " 0" } else { "" }, if e.ret.is_some() { format!("return {back};") } else { String::new() });
    }
    let _ = writeln!(c, "CT_EXPORT void {java}made_1{stamp:016x}(ct_jvm *env, void *me, void *safety) {{\n  (void)env; (void)me; (void)safety;\n#ifdef CT_JAVA_START\n  ct_java_start(env, safety);\n#endif\n}}");
    let free = g.types.values().enumerate().map(|(k, n)| format!("            {k} -> c_{n}_free(h.at)\n")).collect::<String>();
    o += &include_str!("../runtime/codi_jni.kt").replace("@NATIVE@", &native).replace("@MAIN@", &main).replace("@LIB@", lib).replace("@STAMP@", &format!("{stamp:016x}")).replace("@FREE@\n", &free).replace("@OUTSIDE@\n", &outside).replace("@SAFETY_NEW@", &if safe { format!("{safety}()") } else { "null".into() });
    if safe { o += &include_str!("../runtime/codi_safety.kt").replace("@SAFETY@", &safety); }
    Ok((o, c))
}
