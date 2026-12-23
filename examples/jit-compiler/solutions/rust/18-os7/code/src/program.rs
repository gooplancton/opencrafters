//! Bytecode programs: instructions and the text parser.

use std::collections::HashMap;

pub const NUM_REGS: usize = 16;

/// An operand: a register, or (only after optimization) a constant.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Src {
    Reg(u8),
    Imm(i64),
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum BinOp {
    Add,
    Sub,
    Mul,
    Div,
    Rem,
    And,
    Or,
    Xor,
    Shl,
    Shr,
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Cond {
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Inst {
    Nop,
    Const(u8, i64),
    Mov(u8, u8),
    Bin(BinOp, u8, u8, Src),
    Cmp(Cond, u8, u8, Src),
    Jump(usize),
    /// Jump to an instruction if the condition holds.
    Branch(Cond, u8, Src, usize),
    Load(u8, u8),
    Store(u8, u8),
    Call { dest: u8, func: usize, args: [u8; 4], nargs: u8 },
    Ret(u8),
    Print(u8),
}

pub struct Function {
    pub code: Vec<Inst>,
}

pub struct Program {
    pub functions: Vec<Function>,
    pub main: usize,
    pub memory: usize,
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Trap {
    DivisionByZero = 1,
    OutOfBounds = 2,
    StackOverflow = 3,
}

impl Trap {
    pub fn from_code(code: u64) -> Option<Trap> {
        match code {
            1 => Some(Trap::DivisionByZero),
            2 => Some(Trap::OutOfBounds),
            3 => Some(Trap::StackOverflow),
            _ => None,
        }
    }

    pub fn message(self) -> &'static str {
        match self {
            Trap::DivisionByZero => "division by zero",
            Trap::OutOfBounds => "memory access out of bounds",
            Trap::StackOverflow => "stack overflow",
        }
    }
}

/// The semantics of the arithmetic instructions, shared by the interpreter and
/// the constant folder.
#[inline(always)]
pub fn eval_bin(op: BinOp, a: i64, b: i64) -> Result<i64, Trap> {
    Ok(match op {
        BinOp::Add => a.wrapping_add(b),
        BinOp::Sub => a.wrapping_sub(b),
        BinOp::Mul => a.wrapping_mul(b),
        BinOp::Div if b == 0 => return Err(Trap::DivisionByZero),
        BinOp::Div => a.wrapping_div(b),
        BinOp::Rem if b == 0 => return Err(Trap::DivisionByZero),
        BinOp::Rem => a.wrapping_rem(b),
        BinOp::And => a & b,
        BinOp::Or => a | b,
        BinOp::Xor => a ^ b,
        BinOp::Shl => a.wrapping_shl(b as u32),
        BinOp::Shr => a.wrapping_shr(b as u32),
    })
}

#[inline(always)]
pub fn eval_cond(cond: Cond, a: i64, b: i64) -> bool {
    match cond {
        Cond::Eq => a == b,
        Cond::Ne => a != b,
        Cond::Lt => a < b,
        Cond::Le => a <= b,
        Cond::Gt => a > b,
        Cond::Ge => a >= b,
    }
}

/// Splits a line into words, dropping comments and commas.
fn words(line: &str) -> Vec<&str> {
    let code = line.split(';').next().unwrap_or("");
    code.split(|c: char| c.is_whitespace() || c == ',').filter(|w| !w.is_empty()).collect()
}

fn reg(word: &str) -> Result<u8, String> {
    match word.strip_prefix('r').and_then(|n| n.parse::<u8>().ok()) {
        Some(n) if (n as usize) < NUM_REGS => Ok(n),
        _ => Err(format!("expected a register, got `{word}`")),
    }
}

pub fn parse(source: &str) -> Result<Program, String> {
    // First pass: number the functions and the instructions labels point to.
    let mut names = HashMap::new();
    let mut labels: Vec<HashMap<&str, usize>> = Vec::new();
    let mut index = 0;
    for line in source.lines() {
        let words = words(line);
        match words.as_slice() {
            [] | ["memory", _] => {}
            ["func", name] => {
                names.insert(*name, labels.len());
                labels.push(HashMap::new());
                index = 0;
            }
            [word] if word.ends_with(':') => {
                let labels = labels.last_mut().ok_or("label outside of a function")?;
                labels.insert(word.trim_end_matches(':'), index);
            }
            _ => index += 1,
        }
    }

    // Second pass: instructions.
    let mut functions: Vec<Function> = Vec::new();
    let mut memory = 0;
    for (number, line) in source.lines().enumerate() {
        let words = words(line);
        let fail = |message: String| format!("line {}: {message}", number + 1);
        match words.as_slice() {
            [] => continue,
            ["memory", size] => memory = size.parse().map_err(|_| fail(format!("bad size `{size}`")))?,
            ["func", _] => functions.push(Function { code: Vec::new() }),
            [word] if word.ends_with(':') => continue,
            words => {
                let current = functions.len();
                let function = functions.last_mut().ok_or_else(|| fail("instruction outside of a function".into()))?;
                let inst = parse_inst(words, &labels[current - 1], &names).map_err(fail)?;
                function.code.push(inst);
            }
        }
    }
    let main = *names.get("main").ok_or("there's no `main` function")?;
    Ok(Program { functions, main, memory })
}

fn parse_inst(words: &[&str], labels: &HashMap<&str, usize>, names: &HashMap<&str, usize>) -> Result<Inst, String> {
    let label = |name: &str| labels.get(name).copied().ok_or_else(|| format!("unknown label `{name}`"));
    let bin = |op, d, a, b| Ok(Inst::Bin(op, reg(d)?, reg(a)?, Src::Reg(reg(b)?)));
    let cmp = |cond, d, a, b| Ok(Inst::Cmp(cond, reg(d)?, reg(a)?, Src::Reg(reg(b)?)));
    match *words {
        ["const", d, value] => {
            let value = value.parse().map_err(|_| format!("bad constant `{value}`"))?;
            Ok(Inst::Const(reg(d)?, value))
        }
        ["mov", d, a] => Ok(Inst::Mov(reg(d)?, reg(a)?)),
        ["add", d, a, b] => bin(BinOp::Add, d, a, b),
        ["sub", d, a, b] => bin(BinOp::Sub, d, a, b),
        ["mul", d, a, b] => bin(BinOp::Mul, d, a, b),
        ["div", d, a, b] => bin(BinOp::Div, d, a, b),
        ["rem", d, a, b] => bin(BinOp::Rem, d, a, b),
        ["and", d, a, b] => bin(BinOp::And, d, a, b),
        ["or", d, a, b] => bin(BinOp::Or, d, a, b),
        ["xor", d, a, b] => bin(BinOp::Xor, d, a, b),
        ["shl", d, a, b] => bin(BinOp::Shl, d, a, b),
        ["shr", d, a, b] => bin(BinOp::Shr, d, a, b),
        ["eq", d, a, b] => cmp(Cond::Eq, d, a, b),
        ["ne", d, a, b] => cmp(Cond::Ne, d, a, b),
        ["lt", d, a, b] => cmp(Cond::Lt, d, a, b),
        ["le", d, a, b] => cmp(Cond::Le, d, a, b),
        ["jmp", target] => Ok(Inst::Jump(label(target)?)),
        ["jz", a, target] => Ok(Inst::Branch(Cond::Eq, reg(a)?, Src::Imm(0), label(target)?)),
        ["jnz", a, target] => Ok(Inst::Branch(Cond::Ne, reg(a)?, Src::Imm(0), label(target)?)),
        ["load", d, a] => Ok(Inst::Load(reg(d)?, reg(a)?)),
        ["store", a, s] => Ok(Inst::Store(reg(a)?, reg(s)?)),
        ["call", d, name, ref rest @ ..] if rest.len() <= 4 => {
            let func = *names.get(name).ok_or_else(|| format!("unknown function `{name}`"))?;
            let mut args = [0; 4];
            for (slot, word) in args.iter_mut().zip(rest) {
                *slot = reg(word)?;
            }
            Ok(Inst::Call { dest: reg(d)?, func, args, nargs: rest.len() as u8 })
        }
        ["ret", a] => Ok(Inst::Ret(reg(a)?)),
        ["print", a] => Ok(Inst::Print(reg(a)?)),
        _ => Err(format!("unknown instruction `{}`", words.join(" "))),
    }
}
