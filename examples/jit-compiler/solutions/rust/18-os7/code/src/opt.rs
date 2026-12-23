//! Optimizations on bytecode. Instructions are replaced in place (removed
//! ones become `Nop`), so jump targets stay valid.

use crate::program::{eval_bin, eval_cond, BinOp, Cond, Inst, Src, Trap, NUM_REGS};

/// Bit N is set if register N is in the set.
pub type RegSet = u16;

pub fn optimize(code: &mut [Inst]) {
    propagate_constants(code);
    fuse_branches(code);
    remove_dead_code(code);
}

/// Which instructions can be jumped to.
pub fn jump_targets(code: &[Inst]) -> Vec<bool> {
    let mut targets = vec![false; code.len()];
    for inst in code {
        if let Inst::Jump(t) | Inst::Branch(.., t) = *inst {
            targets[t] = true;
        }
    }
    targets
}

/// Tracks registers with a known value through each basic block.
fn propagate_constants(code: &mut [Inst]) {
    let targets = jump_targets(code);
    let mut known: [Option<i64>; NUM_REGS] = [None; NUM_REGS];
    for (i, inst) in code.iter_mut().enumerate() {
        if targets[i] {
            known = [None; NUM_REGS];
        }
        let value = |src: Src| match src {
            Src::Reg(r) => known[r as usize],
            Src::Imm(v) => Some(v),
        };
        let new = match *inst {
            Inst::Mov(d, a) => match known[a as usize] {
                Some(v) => Inst::Const(d, v),
                None => *inst,
            },
            Inst::Bin(op, d, a, b) => fold_bin(op, d, a, b, known[a as usize], value(b)),
            Inst::Cmp(cond, d, a, b) => match (known[a as usize], value(b)) {
                (Some(x), Some(y)) => Inst::Const(d, eval_cond(cond, x, y) as i64),
                (None, Some(y)) => Inst::Cmp(cond, d, a, Src::Imm(y)),
                (Some(x), None) => match b {
                    Src::Reg(b) => Inst::Cmp(swap(cond), d, b, Src::Imm(x)),
                    Src::Imm(_) => *inst,
                },
                (None, None) => *inst,
            },
            Inst::Branch(cond, a, b, target) => match (known[a as usize], value(b)) {
                (Some(x), Some(y)) if eval_cond(cond, x, y) => Inst::Jump(target),
                (Some(_), Some(_)) => Inst::Nop,
                _ => *inst,
            },
            other => other,
        };
        *inst = new;
        if let Some(d) = defined(&new) {
            known[d as usize] = match new {
                Inst::Const(_, v) => Some(v),
                _ => None,
            };
        }
    }
}

fn fold_bin(op: BinOp, d: u8, a: u8, b: Src, x: Option<i64>, y: Option<i64>) -> Inst {
    match (x, y) {
        (Some(x), Some(y)) => match eval_bin(op, x, y) {
            Ok(value) => Inst::Const(d, value),
            Err(Trap::DivisionByZero | Trap::OutOfBounds | Trap::StackOverflow) => Inst::Bin(op, d, a, b),
        },
        (None, Some(y)) => match (op, y) {
            // Must still trap when it runs.
            (BinOp::Div | BinOp::Rem, 0) => Inst::Bin(op, d, a, b),
            (BinOp::Mul, 0) => Inst::Const(d, 0),
            (BinOp::Mul | BinOp::Div, 1) => Inst::Mov(d, a),
            (BinOp::Add | BinOp::Sub | BinOp::Or | BinOp::Xor | BinOp::Shl | BinOp::Shr, 0) => Inst::Mov(d, a),
            (BinOp::Mul, y) if y > 0 && y & (y - 1) == 0 => Inst::Bin(BinOp::Shl, d, a, Src::Imm(y.trailing_zeros() as i64)),
            _ => Inst::Bin(op, d, a, Src::Imm(y)),
        },
        (Some(x), None) => match (op, b) {
            (BinOp::Add | BinOp::Mul | BinOp::And | BinOp::Or | BinOp::Xor, Src::Reg(b)) => fold_bin(op, d, b, Src::Imm(x), None, Some(x)),
            _ => Inst::Bin(op, d, a, b),
        },
        (None, None) => Inst::Bin(op, d, a, b),
    }
}

/// `a cond b` is the same as `b swap(cond) a`.
fn swap(cond: Cond) -> Cond {
    match cond {
        Cond::Eq => Cond::Eq,
        Cond::Ne => Cond::Ne,
        Cond::Lt => Cond::Gt,
        Cond::Le => Cond::Ge,
        Cond::Gt => Cond::Lt,
        Cond::Ge => Cond::Le,
    }
}

fn negate(cond: Cond) -> Cond {
    match cond {
        Cond::Eq => Cond::Ne,
        Cond::Ne => Cond::Eq,
        Cond::Lt => Cond::Ge,
        Cond::Le => Cond::Gt,
        Cond::Gt => Cond::Le,
        Cond::Ge => Cond::Lt,
    }
}

/// Turns `lt r3, r1, r2` + `jnz r3, label` into one compare-and-branch. The
/// comparison itself is left for dead code elimination.
fn fuse_branches(code: &mut [Inst]) {
    let targets = jump_targets(code);
    for i in 1..code.len() {
        if targets[i] {
            continue;
        }
        if let (Inst::Cmp(cond, d, a, b), Inst::Branch(test @ (Cond::Eq | Cond::Ne), r, Src::Imm(0), target)) = (code[i - 1], code[i]) {
            // The operands must still hold the values that were compared.
            if r == d && a != d && b != Src::Reg(d) {
                let cond = if test == Cond::Ne { cond } else { negate(cond) };
                code[i] = Inst::Branch(cond, a, b, target);
            }
        }
    }
}

/// The register an instruction writes.
pub fn defined(inst: &Inst) -> Option<u8> {
    match *inst {
        Inst::Const(d, _) | Inst::Mov(d, _) | Inst::Bin(_, d, ..) | Inst::Cmp(_, d, ..) | Inst::Load(d, _) => Some(d),
        Inst::Call { dest, .. } => Some(dest),
        _ => None,
    }
}

/// Calls `f` with every register an instruction reads.
pub fn for_each_use(inst: &Inst, mut f: impl FnMut(u8)) {
    match *inst {
        Inst::Nop | Inst::Const(..) | Inst::Jump(_) => {}
        Inst::Mov(_, a) | Inst::Load(_, a) | Inst::Ret(a) | Inst::Print(a) => f(a),
        Inst::Store(a, s) => {
            f(a);
            f(s);
        }
        Inst::Bin(_, _, a, b) | Inst::Cmp(_, _, a, b) | Inst::Branch(_, a, b, _) => {
            f(a);
            if let Src::Reg(b) = b {
                f(b);
            }
        }
        Inst::Call { args, nargs, .. } => args[..nargs as usize].iter().for_each(|&r| f(r)),
    }
}

/// The registers whose value is still needed before each instruction.
pub fn live_before(code: &[Inst]) -> Vec<RegSet> {
    let mut live = vec![0; code.len()];
    loop {
        let mut changed = false;
        for i in (0..code.len()).rev() {
            let next = |i: usize| live.get(i + 1).copied().unwrap_or(0);
            let mut set: RegSet = match code[i] {
                Inst::Jump(t) => live[t],
                Inst::Branch(.., t) => live[t] | next(i),
                Inst::Ret(_) => 0,
                _ => next(i),
            };
            if let Some(d) = defined(&code[i]) {
                set &= !(1 << d);
            }
            for_each_use(&code[i], |r| set |= 1 << r);
            if live[i] != set {
                live[i] = set;
                changed = true;
            }
        }
        if !changed {
            return live;
        }
    }
}

/// Removes instructions that have no effect except writing a dead register.
fn remove_dead_code(code: &mut [Inst]) {
    loop {
        let live = live_before(code);
        let mut changed = false;
        for i in 0..code.len() - 1 {
            let removable = match code[i] {
                Inst::Const(..) | Inst::Mov(..) | Inst::Cmp(..) => true,
                Inst::Bin(BinOp::Div | BinOp::Rem, _, _, b) => matches!(b, Src::Imm(_)),
                Inst::Bin(..) => true,
                _ => false, // loads can trap, calls can do anything
            };
            if removable && defined(&code[i]).is_some_and(|d| live[i + 1] & (1 << d) == 0) {
                code[i] = Inst::Nop;
                changed = true;
            }
        }
        if !changed {
            return;
        }
    }
}
