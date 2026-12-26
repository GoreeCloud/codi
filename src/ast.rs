use crate::lexer::Pos;

#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum Type { Int, Float, Bool, Text, Nothing, Never, List(Box<Type>), Secret(Box<Type>), Fallible(Box<Type>),
    /// A function as a value: what it takes and what it gives back.
    Func(Vec<Type>, Box<Type>),
    /// A struct or enum. After checking, the name is global and includes type arguments, as in `Map[Text, Int]`.
    User(String),
    /// As written: a generic type with its arguments. The checker turns it into `User`.
    App(String, Vec<Type>),
    /// A type parameter while a generic definition is checked. The name is unique.
    Param(String) }

/// Names as people wrote them: no module path for the prelude, no numbering of type parameters.
pub fn pretty(s: &str) -> String {
    let mut o = String::new(); let mut c = s.chars().peekable();
    while let Some(x) = c.next() { if x == '\'' { while c.peek().map_or(false, |d| d.is_ascii_digit()) { c.next(); } } else { o.push(x); } }
    o.replace("std.prelude.", "")
}

impl std::fmt::Display for Type {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        match self {
            Type::Int => write!(f, "Int"), Type::Float => write!(f, "Float"), Type::Bool => write!(f, "Bool"), Type::Text => write!(f, "Text"),
            Type::Nothing => write!(f, "Nothing"), Type::Never => write!(f, "Never"),
            Type::List(t) => write!(f, "List[{t}]"), Type::Secret(t) => write!(f, "Secret[{t}]"),
            Type::Fallible(t) if **t == Type::Nothing => write!(f, "!"),
            Type::Fallible(t) => write!(f, "{t}!"), Type::User(n) | Type::Param(n) => write!(f, "{}", pretty(n)),
            Type::Func(a, r) => { write!(f, "fn({})", a.iter().map(|t| t.to_string()).collect::<Vec<_>>().join(", "))?; if **r == Type::Nothing { Ok(()) } else { write!(f, " -> {r}") } }
            Type::App(n, a) => write!(f, "{n}[{}]", a.iter().map(|t| t.to_string()).collect::<Vec<_>>().join(", ")),
        }
    }
}

#[derive(Clone, Debug)]
pub struct Expr { pub pos: Pos, pub kind: Kind }

#[derive(Clone, Debug)]
pub enum Part { Lit(String), Expr(Expr) }

#[derive(Clone, Debug)]
pub enum Handler { Value(Box<Expr>), Block(String, Vec<Stmt>) }

#[derive(Clone, Debug)]
pub enum Pattern { /** It could not be read. These names stood in it. */ Bad(Vec<String>), Wild, Int(i64), Text(String), Bool(bool), Variant(String, Vec<String>) }

#[derive(Clone, Debug)]
pub enum Kind {
    Int(i64), Float(f64), Bool(bool), Text(Vec<Part>), Name(String),
    List(Vec<Expr>), Repeat(Box<Expr>, Box<Expr>),
    Struct(String, Vec<(String, Expr)>),
    Unary(&'static str, Box<Expr>), Binary(&'static str, Box<Expr>, Box<Expr>),
    Call(String, Vec<Expr>), Method(Box<Expr>, String, Vec<Expr>),
    Field(Box<Expr>, String), Index(Box<Expr>, Box<Expr>),
    If(Box<Expr>, Vec<Stmt>, Option<Vec<Stmt>>), Match(Box<Expr>, Vec<(Pattern, Pos, Vec<Stmt>)>),
    Block(Vec<Stmt>), Try(Box<Expr>), Catch(Box<Expr>, Handler),
    /// `var x` as an argument: the function may change it.
    Var(Box<Expr>),
    /// Calls the function that an expression gives, as in `make(5)(1)` or `steps[0](x)`.
    Apply(Box<Expr>, Vec<Expr>),
    /// Only the checker makes this: a value that it has already looked at, by number.
    Ready(usize),
    /// A function without a name. `short`: the body is one expression, whose value is the result.
    Lambda { params: Vec<LambdaParam>, ret: Option<Type>, body: Vec<Stmt>, short: bool },
}

#[derive(Clone, Debug)]
pub struct LambdaParam { pub name: String, pub ty: Option<Type>, pub pos: Pos }

#[derive(Clone, Debug)]
pub struct Stmt { pub pos: Pos, pub kind: StmtKind }

#[derive(Clone, Debug)]
pub enum StmtKind {
    Let { name: String, mutable: bool, ty: Option<Type>, value: Expr },
    Assign(Expr, Option<&'static str>, Expr),
    Expr(Expr), Return(Option<Expr>), Fail(Expr), Expect(Expr, String),
    While(Expr, Vec<Stmt>), ForRange(String, Expr, Expr, Vec<Stmt>), ForEach(String, Expr, Vec<Stmt>),
    Break, Continue,
    /// It could not be read. The names that it would have made, and the blocks in it, which are looked at all the same.
    Bad(Vec<String>, Vec<Vec<Stmt>>),
}

/// A type parameter and what it must support, as in `K: Key`.
pub type Generic = (String, Vec<(String, Pos)>);

#[derive(Clone, Debug)]
pub struct Param { pub name: String, pub ty: Type, pub pos: Pos, pub var: bool }
#[derive(Clone, Debug)]
pub struct Func { pub name: String, pub pos: Pos, pub generics: Vec<Generic>, pub params: Vec<Param>, pub ret: Type, pub uses: Vec<(String, Pos)>, pub body: Vec<Stmt>, pub is_test: bool, pub public: bool, /** Other languages may call it. */ pub exported: bool }
#[derive(Clone, Debug)]
pub struct Field { pub name: String, pub ty: Type, pub public: bool }
#[derive(Clone, Debug)]
pub enum Shape { Struct(Vec<Field>), Enum(Vec<(String, Vec<Type>)>) }
#[derive(Clone, Debug)]
pub struct TypeDef { pub name: String, pub pos: Pos, pub generics: Vec<Generic>, /** Interfaces it keeps to, as in `struct Circle: Shape`. */ pub promises: Vec<(String, Pos)>, /** Where each field or variant stands. */ pub places: Vec<Pos>, pub shape: Shape, pub public: bool }
/// What a type has to be able to do. The functions have no body, and `self` has the type `Self`.
#[derive(Clone, Debug)]
pub struct Interface { pub name: String, pub pos: Pos, pub funcs: Vec<Func>, pub public: bool }

#[derive(Default, Debug)]
pub struct Program {
    pub uses: Vec<(Vec<String>, Pos)>,
    pub funcs: Vec<Func>,
    pub types: Vec<TypeDef>,
    pub interfaces: Vec<Interface>,
    pub consts: Vec<(String, Expr, Pos, bool)>,
    /// Names whose declaration could not be read.
    pub broken: Vec<String>,
}
/// One source file. The main file has an empty name. `uses` maps the short name to the full one.
pub struct Module { pub name: String, pub file: String, pub src: String, pub prog: Program, pub uses: Vec<(String, String)> }
