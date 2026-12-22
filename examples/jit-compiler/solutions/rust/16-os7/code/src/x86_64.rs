//! x86-64 code generation.
//!
//! r15 holds the `Vm` pointer, rbx, rbp and r12-r14 hold bytecode registers,
//! and rax, rcx and rdx are scratch. Spilled registers live at [rsp + 8 * n].

use crate::jit::{Frame, Label, Labels, Loc, Operand};
use crate::program::{BinOp, Cond, Trap};
use crate::vm::{print_helper, DEPTH, MAX_DEPTH, MEM_LEN, MEM_PTR, SAVED_SP, TRAP};

const RAX: u8 = 0;
const RCX: u8 = 1;
const RDX: u8 = 2;
const RBX: u8 = 3;
const RSP: u8 = 4;
const RBP: u8 = 5;
const RSI: u8 = 6;
const RDI: u8 = 7;
const R12: u8 = 12;
const R13: u8 = 13;
const R14: u8 = 14;
const R15: u8 = 15;

pub const ALLOCATABLE: [u8; 5] = [RBX, RBP, R12, R13, R14];
const ARGS: [u8; 4] = [RDI, RSI, RDX, RCX];
const VM: u8 = R15;

// Condition codes, as used by jcc (0F 80+cc) and setcc (0F 90+cc).
const CC_AE: u8 = 0x3;
const CC_E: u8 = 0x4;
const CC_NE: u8 = 0x5;
const CC_A: u8 = 0x7;

fn cc(cond: Cond) -> u8 {
    match cond {
        Cond::Eq => CC_E,
        Cond::Ne => CC_NE,
        Cond::Lt => 0xc,
        Cond::Ge => 0xd,
        Cond::Le => 0xe,
        Cond::Gt => 0xf,
    }
}

/// A register or a memory operand (base + displacement).
#[derive(Clone, Copy, PartialEq)]
enum Rm {
    Reg(u8),
    Mem(u8, i32),
}

fn rm(loc: Loc) -> Rm {
    match loc {
        Loc::Reg(r) => Rm::Reg(r),
        Loc::Slot(n) => Rm::Mem(RSP, 8 * n as i32),
    }
}

#[derive(Default)]
pub struct Asm {
    code: Vec<u8>,
    pub labels: Labels,
    /// (position of a rel32, the label it refers to)
    fixups: Vec<(usize, Label)>,
}

impl Asm {
    // ---- encoding

    /// REX.W + opcode + ModRM (and SIB, displacement).
    fn op(&mut self, opcode: &[u8], reg: u8, rm: Rm) {
        let base = match rm {
            Rm::Reg(r) | Rm::Mem(r, _) => r,
        };
        self.code.push(0x48 | (reg >> 3) << 2 | base >> 3);
        self.code.extend(opcode);
        let reg = (reg & 7) << 3;
        match rm {
            Rm::Reg(r) => self.code.push(0xc0 | reg | r & 7),
            Rm::Mem(base, disp) => {
                let disp8 = i8::try_from(disp);
                self.code.push(if disp8.is_ok() { 0x40 } else { 0x80 } | reg | base & 7);
                if base & 7 == RSP {
                    self.code.push(0x24); // rsp and r12 need a SIB byte
                }
                match disp8 {
                    Ok(disp) => self.code.push(disp as u8),
                    Err(_) => self.code.extend(disp.to_le_bytes()),
                }
            }
        }
    }

    /// add/or/and/sub/xor/cmp with an immediate: `ext` selects the operation.
    fn op_imm(&mut self, ext: u8, rm: Rm, imm: i32) {
        if let Ok(imm) = i8::try_from(imm) {
            self.op(&[0x83], ext, rm);
            self.code.push(imm as u8);
        } else {
            self.op(&[0x81], ext, rm);
            self.code.extend(imm.to_le_bytes());
        }
    }

    fn get(&mut self, reg: u8, from: Rm) {
        if from != Rm::Reg(reg) {
            self.op(&[0x8b], reg, from);
        }
    }

    fn put(&mut self, to: Rm, reg: u8) {
        if to != Rm::Reg(reg) {
            self.op(&[0x89], reg, to);
        }
    }

    fn constant_reg(&mut self, reg: u8, value: i64) {
        if value == 0 {
            self.op(&[0x31], reg, Rm::Reg(reg)); // xor reg, reg
        } else if let Ok(value) = i32::try_from(value) {
            self.op(&[0xc7], 0, Rm::Reg(reg));
            self.code.extend(value.to_le_bytes());
        } else {
            self.code.extend([0x48 | reg >> 3, 0xb8 | reg & 7]);
            self.code.extend(value.to_le_bytes());
        }
    }

    fn push(&mut self, reg: u8) {
        self.code.extend([0x40 | reg >> 3, 0x50 | reg & 7]);
    }

    fn pop(&mut self, reg: u8) {
        self.code.extend([0x40 | reg >> 3, 0x58 | reg & 7]);
    }

    fn rel32(&mut self, label: Label) {
        self.fixups.push((self.code.len(), label));
        self.code.extend([0; 4]);
    }

    fn jcc(&mut self, cc: u8, label: Label) {
        self.code.extend([0x0f, 0x80 | cc]);
        self.rel32(label);
    }

    /// The operand as something an instruction can read: constants that don't
    /// fit in an immediate go through rcx.
    fn src(&mut self, operand: Operand) -> Result<Rm, i32> {
        match operand {
            Operand::Loc(loc) => Ok(rm(loc)),
            Operand::Imm(value) => match i32::try_from(value) {
                Ok(value) => Err(value),
                Err(_) => {
                    self.constant_reg(RCX, value);
                    Ok(Rm::Reg(RCX))
                }
            },
        }
    }

    // ---- labels

    pub fn bind(&mut self, label: Label) {
        self.labels.bind(label, self.code.len());
    }

    pub fn finish(mut self) -> Vec<u8> {
        for (at, label) in self.fixups {
            let offset = self.labels.position(label) as i64 - (at as i64 + 4);
            self.code[at..at + 4].copy_from_slice(&(offset as i32).to_le_bytes());
        }
        self.code
    }

    // ---- frames

    /// fn(vm: rdi, regs: rsi) -> rax. Saves everything the generated code
    /// changes, so a trap can come straight back to `exit`.
    pub fn entry(&mut self, target: Label, exit: Label) {
        let saved = [RBX, RBP, R12, R13, R14, R15];
        saved.iter().for_each(|&r| self.push(r));
        self.op_imm(5, Rm::Reg(RSP), 8); // align the stack to 16 bytes
        self.put(Rm::Reg(VM), RDI);
        self.put(Rm::Mem(VM, SAVED_SP), RSP);
        self.put(Rm::Reg(RAX), RSI); // for receive_from_array
        for (i, reg) in ARGS.into_iter().enumerate() {
            self.get(reg, Rm::Mem(RAX, 8 * i as i32));
        }
        self.call(target);
        self.bind(exit);
        self.op_imm(0, Rm::Reg(RSP), 8);
        saved.iter().rev().for_each(|&r| self.pop(r));
        self.code.push(0xc3);
    }

    fn frame_size(frame: &Frame) -> i32 {
        // The return address and the saved registers are on the stack too.
        let words = 1 + frame.saved.len() as i32 + frame.slots as i32;
        8 * (frame.slots as i32 + words % 2)
    }

    pub fn prologue(&mut self, frame: &Frame, overflow: Label) {
        frame.saved.iter().for_each(|&r| self.push(r));
        if Self::frame_size(frame) > 0 {
            self.op_imm(5, Rm::Reg(RSP), Self::frame_size(frame));
        }
        self.op_imm(0, Rm::Mem(VM, DEPTH), 1);
        self.op_imm(7, Rm::Mem(VM, DEPTH), MAX_DEPTH as i32);
        self.jcc(CC_A, overflow);
    }

    pub fn ret(&mut self, frame: &Frame, value: Loc) {
        self.get(RAX, rm(value));
        self.op_imm(5, Rm::Mem(VM, DEPTH), 1);
        if Self::frame_size(frame) > 0 {
            self.op_imm(0, Rm::Reg(RSP), Self::frame_size(frame));
        }
        frame.saved.iter().rev().for_each(|&r| self.pop(r));
        self.code.push(0xc3);
    }

    pub fn receive_arg(&mut self, loc: Loc, index: usize) {
        self.put(rm(loc), ARGS[index]);
    }

    pub fn receive_from_array(&mut self, loc: Loc, index: usize) {
        self.get(RCX, Rm::Mem(RAX, 8 * index as i32));
        self.put(rm(loc), RCX);
    }

    pub fn pass_arg(&mut self, index: usize, value: Operand) {
        match value {
            Operand::Loc(loc) => self.get(ARGS[index], rm(loc)),
            Operand::Imm(value) => self.constant_reg(ARGS[index], value),
        }
    }

    pub fn call(&mut self, target: Label) {
        self.code.push(0xe8);
        self.rel32(target);
    }

    pub fn take_result(&mut self, loc: Loc) {
        self.put(rm(loc), RAX);
    }

    pub fn trap(&mut self, trap: Trap, exit: Label) {
        self.op(&[0xc7], 0, Rm::Mem(VM, TRAP));
        self.code.extend((trap as i32).to_le_bytes());
        self.get(RSP, Rm::Mem(VM, SAVED_SP));
        self.jump(exit);
    }

    // ---- instructions

    pub fn jump(&mut self, target: Label) {
        self.code.push(0xe9);
        self.rel32(target);
    }

    pub fn constant(&mut self, d: Loc, value: i64) {
        match d {
            Loc::Reg(r) => self.constant_reg(r, value),
            Loc::Slot(_) => {
                self.constant_reg(RAX, value);
                self.put(rm(d), RAX);
            }
        }
    }

    pub fn mov(&mut self, d: Loc, a: Loc) {
        match (d, a) {
            (Loc::Reg(d), a) => self.get(d, rm(a)),
            (d, Loc::Reg(a)) => self.put(rm(d), a),
            _ => {
                self.get(RAX, rm(a));
                self.put(rm(d), RAX);
            }
        }
    }

    pub fn bin(&mut self, op: BinOp, d: Loc, a: Loc, b: Operand, division_trap: Label) {
        if matches!(op, BinOp::Div | BinOp::Rem) {
            return self.divide(op, d, a, b, division_trap);
        }
        // d = a op d: swap the operands if the order doesn't matter.
        let commutative = matches!(op, BinOp::Add | BinOp::Mul | BinOp::And | BinOp::Or | BinOp::Xor);
        let (a, b) = match b {
            Operand::Loc(b) if commutative && b == d => (b, Operand::Loc(a)),
            _ => (a, b),
        };
        // Compute in place, unless that would overwrite b before it's used.
        let target = match d {
            Loc::Reg(r) if b != Operand::Loc(d) || a == d => r,
            _ => RAX,
        };
        let b = self.src(b);
        if let (BinOp::Mul, Err(imm)) = (op, b) {
            self.op(&[0x69], target, rm(a));
            self.code.extend(imm.to_le_bytes());
            return self.put(rm(d), target);
        }
        if let (BinOp::Shl | BinOp::Shr, Ok(count)) = (op, b) {
            self.get(RCX, count); // before writing the target: they may be the same
        }
        self.get(target, rm(a));
        let (opcode, ext): (&[u8], u8) = match op {
            BinOp::Add => (&[0x03], 0),
            BinOp::Or => (&[0x0b], 1),
            BinOp::And => (&[0x23], 4),
            BinOp::Sub => (&[0x2b], 5),
            BinOp::Xor => (&[0x33], 6),
            BinOp::Mul => (&[0x0f, 0xaf], 0),
            BinOp::Shl => (&[0xd3], 4),
            BinOp::Shr => (&[0xd3], 7),
            BinOp::Div | BinOp::Rem => unreachable!(),
        };
        match (op, b) {
            (BinOp::Shl | BinOp::Shr, Ok(_)) => self.op(opcode, ext, Rm::Reg(target)),
            (BinOp::Shl | BinOp::Shr, Err(count)) => {
                self.op(&[0xc1], ext, Rm::Reg(target));
                self.code.push(count as u8 & 63);
            }
            (_, Ok(b)) => self.op(opcode, target, b),
            (_, Err(imm)) => self.op_imm(ext, Rm::Reg(target), imm),
        }
        self.put(rm(d), target);
    }

    fn divide(&mut self, op: BinOp, d: Loc, a: Loc, b: Operand, division_trap: Label) {
        match b {
            Operand::Loc(b) => self.get(RCX, rm(b)),
            Operand::Imm(value) => self.constant_reg(RCX, value),
        }
        self.get(RAX, rm(a));
        let done = self.labels.create();
        if let Operand::Loc(_) = b {
            self.op(&[0x85], RCX, Rm::Reg(RCX)); // test rcx, rcx
            self.jcc(CC_E, division_trap);
        }
        if matches!(b, Operand::Loc(_) | Operand::Imm(-1)) {
            // idiv faults on i64::MIN / -1, so -1 gets its own path.
            let normal = self.labels.create();
            self.op_imm(7, Rm::Reg(RCX), -1);
            self.jcc(CC_NE, normal);
            if op == BinOp::Div {
                self.op(&[0xf7], 3, Rm::Reg(RAX)); // neg rax
            } else {
                self.constant_reg(RAX, 0);
            }
            self.jump(done);
            self.bind(normal);
        }
        self.code.extend([0x48, 0x99]); // cqo
        self.op(&[0xf7], 7, Rm::Reg(RCX)); // idiv rcx
        if op == BinOp::Rem {
            self.get(RAX, Rm::Reg(RDX));
        }
        self.bind(done);
        self.put(rm(d), RAX);
    }

    fn flags(&mut self, a: Loc, b: Operand) {
        match (a, self.src(b)) {
            (Loc::Reg(a), Err(0)) => self.op(&[0x85], a, Rm::Reg(a)), // test a, a
            (a, Err(imm)) => self.op_imm(7, rm(a), imm),
            (Loc::Reg(a), Ok(b)) => self.op(&[0x3b], a, b),
            (a, Ok(b)) => {
                self.get(RAX, rm(a));
                self.op(&[0x3b], RAX, b);
            }
        }
    }

    pub fn compare(&mut self, cond: Cond, d: Loc, a: Loc, b: Operand) {
        self.flags(a, b);
        self.code.extend([0x0f, 0x90 | cc(cond), 0xc0]); // setcc al
        let target = if let Loc::Reg(d) = d { d } else { RAX };
        self.op(&[0x0f, 0xb6], target, Rm::Reg(RAX)); // movzx target, al
        self.put(rm(d), target);
    }

    pub fn branch(&mut self, cond: Cond, a: Loc, b: Operand, target: Label) {
        self.flags(a, b);
        self.jcc(cc(cond), target);
    }

    /// Checks the index in `a` and returns the register it's in, with the
    /// address of the memory in rcx.
    fn index(&mut self, a: Loc, bounds_trap: Label) -> u8 {
        let index = if let Loc::Reg(a) = a { a } else { RAX };
        self.get(index, rm(a));
        self.op(&[0x3b], index, Rm::Mem(VM, MEM_LEN));
        self.jcc(CC_AE, bounds_trap); // unsigned: catches negative indexes too
        self.get(RCX, Rm::Mem(VM, MEM_PTR));
        index
    }

    /// mov between a register and [rcx + index * 8].
    fn memory_op(&mut self, opcode: u8, reg: u8, index: u8) {
        self.code.extend([0x48 | (reg >> 3) << 2 | (index >> 3) << 1, opcode, (reg & 7) << 3 | 4, 0xc0 | (index & 7) << 3 | RCX]);
    }

    pub fn load(&mut self, d: Loc, a: Loc, bounds_trap: Label) {
        let index = self.index(a, bounds_trap);
        let target = if let Loc::Reg(d) = d { d } else { RAX };
        self.memory_op(0x8b, target, index);
        self.put(rm(d), target);
    }

    pub fn store(&mut self, a: Loc, value: Loc, bounds_trap: Label) {
        let index = self.index(a, bounds_trap);
        let source = if let Loc::Reg(r) = value { r } else { RDX };
        self.get(source, rm(value));
        self.memory_op(0x89, source, index);
    }

    pub fn print(&mut self, value: Loc) {
        self.get(RSI, rm(value));
        self.get(RDI, Rm::Reg(VM));
        self.constant_reg(RAX, print_helper as *const () as i64);
        self.code.extend([0xff, 0xd0]); // call rax
    }
}
