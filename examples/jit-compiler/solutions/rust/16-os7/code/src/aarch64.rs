//! arm64 (aarch64) code generation.
//!
//! x19 holds the `Vm` pointer, x20-x28 hold bytecode registers, and x9-x12 are
//! scratch. A frame has the saved registers at the bottom, then the spilled
//! bytecode registers.

use crate::jit::{Frame, Label, Labels, Loc, Operand};
use crate::program::{BinOp, Cond, Trap};
use crate::vm::{print_helper, DEPTH, MAX_DEPTH, MEM_LEN, MEM_PTR, SAVED_SP, TRAP};

const VM: u32 = 19;
const LR: u32 = 30;
/// Register 31 is the zero register or the stack pointer, depending on the
/// instruction.
const ZR: u32 = 31;
const SP: u32 = 31;
// Scratch registers.
const A: u32 = 9;
const B: u32 = 10;
const RESULT: u32 = 11;
const TMP: u32 = 12;

pub const ALLOCATABLE: [u8; 9] = [20, 21, 22, 23, 24, 25, 26, 27, 28];

const CC_HS: u32 = 2;
const CC_HI: u32 = 8;

fn cc(cond: Cond) -> u32 {
    match cond {
        Cond::Eq => 0,
        Cond::Ne => 1,
        Cond::Ge => 10,
        Cond::Lt => 11,
        Cond::Gt => 12,
        Cond::Le => 13,
    }
}

enum Fixup {
    /// b and bl: 26 bits.
    Imm26,
    /// b.cond, cbz and cbnz: 19 bits.
    Imm19,
}

#[derive(Default)]
pub struct Asm {
    code: Vec<u32>,
    pub labels: Labels,
    fixups: Vec<(usize, Label, Fixup)>,
    /// Where the spilled registers of the current function start.
    slots_at: u32,
}

impl Asm {
    // ---- encoding

    fn emit(&mut self, word: u32) {
        self.code.push(word);
    }

    /// A three-register instruction.
    fn rrr(&mut self, base: u32, d: u32, n: u32, m: u32) {
        self.emit(base | m << 16 | n << 5 | d);
    }

    /// add (or sub) with a 12-bit immediate.
    fn add_imm(&mut self, d: u32, n: u32, imm: u32) {
        self.emit(0x9100_0000 | imm << 10 | n << 5 | d);
    }

    fn sub_imm(&mut self, d: u32, n: u32, imm: u32) {
        self.emit(0xd100_0000 | imm << 10 | n << 5 | d);
    }

    fn ldr(&mut self, t: u32, base: u32, offset: u32) {
        self.emit(0xf940_0000 | (offset / 8) << 10 | base << 5 | t);
    }

    fn str(&mut self, t: u32, base: u32, offset: u32) {
        self.emit(0xf900_0000 | (offset / 8) << 10 | base << 5 | t);
    }

    fn move_reg(&mut self, d: u32, m: u32) {
        if d != m {
            self.rrr(0xaa00_0000, d, ZR, m); // orr d, xzr, m
        }
    }

    /// movz or movn, then a movk for each other 16-bit piece that needs one.
    fn constant_reg(&mut self, d: u32, value: i64) {
        let piece = |i: u32| (value >> (16 * i)) as u32 & 0xffff;
        let ones = (0..4).filter(|&i| piece(i) == 0xffff).count();
        let zeros = (0..4).filter(|&i| piece(i) == 0).count();
        let (base, fill) = if ones > zeros { (0x9280_0000, 0xffff) } else { (0xd280_0000, 0) };
        let first = (0..4).find(|&i| piece(i) != fill).unwrap_or(0);
        self.emit(base | first << 21 | (piece(first) ^ fill) << 5 | d);
        for i in first + 1..4 {
            if piece(i) != fill {
                self.emit(0xf280_0000 | i << 21 | piece(i) << 5 | d);
            }
        }
    }

    /// The register `loc` is in, loading it into `scratch` if it's spilled.
    fn get(&mut self, loc: Loc, scratch: u32) -> u32 {
        match loc {
            Loc::Reg(r) => r as u32,
            Loc::Slot(n) => {
                self.ldr(scratch, SP, self.slots_at + 8 * n as u32);
                scratch
            }
        }
    }

    fn operand(&mut self, operand: Operand, scratch: u32) -> u32 {
        match operand {
            Operand::Loc(loc) => self.get(loc, scratch),
            Operand::Imm(0) => ZR,
            Operand::Imm(value) => {
                self.constant_reg(scratch, value);
                scratch
            }
        }
    }

    /// The register to compute `d` in. Follow with `put`.
    fn target(&self, d: Loc) -> u32 {
        match d {
            Loc::Reg(r) => r as u32,
            Loc::Slot(_) => RESULT,
        }
    }

    fn put(&mut self, d: Loc, reg: u32) {
        match d {
            Loc::Reg(r) => self.move_reg(r as u32, reg),
            Loc::Slot(n) => self.str(reg, SP, self.slots_at + 8 * n as u32),
        }
    }

    fn jump_to(&mut self, base: u32, label: Label, kind: Fixup) {
        self.fixups.push((self.code.len(), label, kind));
        self.emit(base);
    }

    fn b_cond(&mut self, cc: u32, label: Label) {
        self.jump_to(0x5400_0000 | cc, label, Fixup::Imm19);
    }

    // ---- labels

    pub fn bind(&mut self, label: Label) {
        self.labels.bind(label, self.code.len());
    }

    pub fn finish(mut self) -> Vec<u8> {
        for (at, label, kind) in self.fixups {
            let offset = self.labels.position(label) as i64 - at as i64; // in instructions
            self.code[at] |= match kind {
                Fixup::Imm26 => {
                    assert!((-(1 << 25)..1 << 25).contains(&offset), "jump too far");
                    offset as u32 & 0x03ff_ffff
                }
                Fixup::Imm19 => {
                    assert!((-(1 << 18)..1 << 18).contains(&offset), "branch too far");
                    (offset as u32 & 0x7ffff) << 5
                }
            };
        }
        self.code.iter().flat_map(|word| word.to_le_bytes()).collect()
    }

    // ---- frames

    /// fn(vm: x0, regs: x1) -> x0. Saves everything the generated code changes,
    /// so a trap can come straight back to `exit`.
    pub fn entry(&mut self, target: Label, exit: Label) {
        self.sub_imm(SP, SP, 96);
        for r in 19..=28 {
            self.str(r, SP, 8 * (r - 19));
        }
        self.str(LR, SP, 80);
        self.move_reg(VM, 0);
        self.add_imm(A, SP, 0); // mov x9, sp
        self.str(A, VM, SAVED_SP as u32);
        self.move_reg(A, 1); // for receive_from_array
        for i in 0..4 {
            self.ldr(i, A, 8 * i);
        }
        self.call(target);
        self.bind(exit);
        for r in 19..=28 {
            self.ldr(r, SP, 8 * (r - 19));
        }
        self.ldr(LR, SP, 80);
        self.add_imm(SP, SP, 96);
        self.emit(0xd65f_03c0); // ret
    }

    fn frame_size(frame: &Frame) -> u32 {
        let words = 1 + frame.saved.len() as u32 + frame.slots as u32;
        8 * (words + words % 2) // sp must stay a multiple of 16
    }

    pub fn prologue(&mut self, frame: &Frame, overflow: Label) {
        self.slots_at = 8 * (1 + frame.saved.len() as u32);
        self.sub_imm(SP, SP, Self::frame_size(frame));
        self.str(LR, SP, 0);
        for (i, &r) in frame.saved.iter().enumerate() {
            self.str(r as u32, SP, 8 * (i as u32 + 1));
        }
        self.ldr(B, VM, DEPTH as u32);
        self.add_imm(B, B, 1);
        self.str(B, VM, DEPTH as u32);
        self.constant_reg(TMP, MAX_DEPTH as i64);
        self.rrr(0xeb00_0000, ZR, B, TMP);
        self.b_cond(CC_HI, overflow);
    }

    pub fn ret(&mut self, frame: &Frame, value: Loc) {
        let value = self.get(value, A);
        self.move_reg(0, value);
        self.ldr(B, VM, DEPTH as u32);
        self.sub_imm(B, B, 1);
        self.str(B, VM, DEPTH as u32);
        self.ldr(LR, SP, 0);
        for (i, &r) in frame.saved.iter().enumerate() {
            self.ldr(r as u32, SP, 8 * (i as u32 + 1));
        }
        self.add_imm(SP, SP, Self::frame_size(frame));
        self.emit(0xd65f_03c0); // ret
    }

    pub fn receive_arg(&mut self, loc: Loc, index: usize) {
        self.put(loc, index as u32);
    }

    pub fn receive_from_array(&mut self, loc: Loc, index: usize) {
        let target = self.target(loc);
        self.ldr(target, A, 8 * index as u32);
        self.put(loc, target);
    }

    pub fn pass_arg(&mut self, index: usize, value: Operand) {
        let reg = self.operand(value, index as u32);
        self.move_reg(index as u32, reg);
    }

    pub fn call(&mut self, target: Label) {
        self.jump_to(0x9400_0000, target, Fixup::Imm26);
    }

    pub fn take_result(&mut self, loc: Loc) {
        self.put(loc, 0);
    }

    pub fn trap(&mut self, trap: Trap, exit: Label) {
        self.constant_reg(A, trap as i64);
        self.str(A, VM, TRAP as u32);
        self.ldr(A, VM, SAVED_SP as u32);
        self.add_imm(SP, A, 0); // mov sp, x9
        self.jump(exit);
    }

    // ---- instructions

    pub fn jump(&mut self, target: Label) {
        self.jump_to(0x1400_0000, target, Fixup::Imm26);
    }

    pub fn constant(&mut self, d: Loc, value: i64) {
        let target = self.target(d);
        self.constant_reg(target, value);
        self.put(d, target);
    }

    pub fn mov(&mut self, d: Loc, a: Loc) {
        let target = self.target(d);
        let a = self.get(a, target);
        self.put(d, a);
    }

    pub fn bin(&mut self, op: BinOp, d: Loc, a: Loc, b: Operand, division_trap: Label) {
        let target = self.target(d);
        let a = self.get(a, A);
        match (op, b) {
            (BinOp::Add, Operand::Imm(v @ 0..=4095)) | (BinOp::Sub, Operand::Imm(v @ -4095..=-1)) => self.add_imm(target, a, v.unsigned_abs() as u32),
            (BinOp::Sub, Operand::Imm(v @ 0..=4095)) | (BinOp::Add, Operand::Imm(v @ -4095..=-1)) => self.sub_imm(target, a, v.unsigned_abs() as u32),
            (BinOp::Shl, Operand::Imm(count)) => {
                let count = count as u32 & 63; // lsl is an alias of ubfm
                self.emit(0xd340_0000 | ((64 - count) & 63) << 16 | (63 - count) << 10 | a << 5 | target);
            }
            (BinOp::Shr, Operand::Imm(count)) => {
                self.emit(0x9340_fc00 | (count as u32 & 63) << 16 | a << 5 | target); // asr
            }
            _ => {
                let register = self.operand(b, B);
                if let (BinOp::Div | BinOp::Rem, Operand::Loc(_)) = (op, b) {
                    self.jump_to(0xb400_0000 | register, division_trap, Fixup::Imm19); // cbz
                }
                let base = match op {
                    BinOp::Add => 0x8b00_0000,
                    BinOp::Sub => 0xcb00_0000,
                    BinOp::Mul => 0x9b00_7c00,
                    BinOp::Div | BinOp::Rem => 0x9ac0_0c00, // i64::MIN / -1 wraps here
                    BinOp::And => 0x8a00_0000,
                    BinOp::Or => 0xaa00_0000,
                    BinOp::Xor => 0xca00_0000,
                    BinOp::Shl => 0x9ac0_2000,
                    BinOp::Shr => 0x9ac0_2800,
                };
                if op == BinOp::Rem {
                    self.rrr(base, TMP, a, register);
                    self.rrr(0x9b00_8000 | a << 10, target, TMP, register); // msub: a - quotient * b
                } else {
                    self.rrr(base, target, a, register);
                }
            }
        }
        self.put(d, target);
    }

    fn flags(&mut self, a: Loc, b: Operand) {
        let a = self.get(a, A);
        match b {
            Operand::Imm(v @ 0..=4095) => self.emit(0xf100_001f | (v as u32) << 10 | a << 5), // cmp
            Operand::Imm(v @ -4095..=-1) => self.emit(0xb100_001f | (-v as u32) << 10 | a << 5), // cmn
            _ => {
                let b = self.operand(b, B);
                self.rrr(0xeb00_0000, ZR, a, b);
            }
        }
    }

    pub fn compare(&mut self, cond: Cond, d: Loc, a: Loc, b: Operand) {
        self.flags(a, b);
        let target = self.target(d);
        self.emit(0x9a9f_07e0 | (cc(cond) ^ 1) << 12 | target); // cset
        self.put(d, target);
    }

    pub fn branch(&mut self, cond: Cond, a: Loc, b: Operand, target: Label) {
        if let (Cond::Eq | Cond::Ne, Operand::Imm(0)) = (cond, b) {
            let a = self.get(a, A);
            let base = if cond == Cond::Eq { 0xb400_0000 } else { 0xb500_0000 }; // cbz, cbnz
            return self.jump_to(base | a, target, Fixup::Imm19);
        }
        self.flags(a, b);
        self.b_cond(cc(cond), target);
    }

    /// Checks the index in `a` and returns the register it's in, with the
    /// address of the memory in x12.
    fn index(&mut self, a: Loc, bounds_trap: Label) -> u32 {
        let index = self.get(a, A);
        self.ldr(TMP, VM, MEM_LEN as u32);
        self.rrr(0xeb00_0000, ZR, index, TMP);
        self.b_cond(CC_HS, bounds_trap); // unsigned: catches negative indexes too
        self.ldr(TMP, VM, MEM_PTR as u32);
        index
    }

    pub fn load(&mut self, d: Loc, a: Loc, bounds_trap: Label) {
        let index = self.index(a, bounds_trap);
        let target = self.target(d);
        self.rrr(0xf860_7800, target, TMP, index); // ldr target, [x12, index, lsl #3]
        self.put(d, target);
    }

    pub fn store(&mut self, a: Loc, value: Loc, bounds_trap: Label) {
        let index = self.index(a, bounds_trap);
        let value = self.get(value, B);
        self.rrr(0xf820_7800, value, TMP, index);
    }

    pub fn print(&mut self, value: Loc) {
        let value = self.get(value, 1);
        self.move_reg(1, value);
        self.move_reg(0, VM);
        self.constant_reg(A, print_helper as *const () as i64);
        self.emit(0xd63f_0000 | A << 5); // blr x9
    }
}
