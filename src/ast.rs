use crate::lexer::Pos;

#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum Type { Int, Float, Bool, Text, Nothing, Never, List(Box<Type>), Secret(Box<Type>), Fallible(Box<Type>), User(String) }

impl std::fmt::Display for Type {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        match self {
            Type::Int => write!(f, "Int"), Type::Float => write!(f, "Float"), Type::Bool => write!(f, "Bool"), Type::Text => write!(f, "Text"),
            Type::Nothing => write!(f, "Nothing"), Type::Never => write!(f, "Never"),
            Type::List(t) => write!(f, "List[{t}]"), Type::Secret(t) => write!(f, "Secret[{t}]"),
            Type::Fallible(t) if **t == Type::Nothing => write!(f, "!"),
            Type::Fallible(t) => write!(f, "{t}!"), Type::User(n) => write!(f, "{n}"),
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
pub enum Pattern { Wild, Int(i64), Text(String), Bool(bool), Variant(String, Vec<String>) }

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
}

#[derive(Clone, Debug)]
pub struct Stmt { pub pos: Pos, pub kind: StmtKind }

#[derive(Clone, Debug)]
pub enum StmtKind {
    Let { name: String, mutable: bool, ty: Option<Type>, value: Expr },
    Assign(Expr, Option<&'static str>, Expr),
    Expr(Expr), Return(Option<Expr>), Fail(Expr), Expect(Expr, String),
    While(Expr, Vec<Stmt>), ForRange(String, Expr, Expr, Vec<Stmt>), ForEach(String, Expr, Vec<Stmt>),
    Break, Continue,
}

#[derive(Clone, Debug)]
pub struct Func { pub name: String, pub pos: Pos, pub params: Vec<(String, Type, Pos)>, pub ret: Type, pub uses: Vec<(String, Pos)>, pub body: Vec<Stmt>, pub is_test: bool }

#[derive(Default, Debug)]
pub struct Program {
    pub funcs: Vec<Func>,
    pub structs: Vec<(String, Vec<(String, Type)>, Pos)>,
    pub enums: Vec<(String, Vec<(String, Vec<Type>)>, Pos)>,
    pub consts: Vec<(String, Expr, Pos)>,
}
