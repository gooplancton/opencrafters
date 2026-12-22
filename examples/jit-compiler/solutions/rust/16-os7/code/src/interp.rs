//! The interpreter, and the tiered mode that switches to compiled code.

use crate::jit::Compiled;
use crate::program::{eval_bin, eval_cond, Inst, Program, Src, Trap, NUM_REGS};
use crate::vm::{Vm, MAX_DEPTH};
use std::collections::HashMap;

/// Calls before a function gets compiled.
const HOT_CALLS: u32 = 1_000;
/// Backward jumps in one function before its running loop gets compiled.
const HOT_LOOPS: u32 = 10_000;

/// With `TIERED = false` this is a plain interpreter: the compiler removes
/// all the counting.
pub struct Interpreter<'a, const TIERED: bool> {
    program: &'a Program,
    calls: Vec<u32>,
    loops: Vec<u32>,
    compiled: Vec<Option<Compiled>>,
    compiled_loops: HashMap<(usize, usize), Compiled>,
}

impl<'a, const TIERED: bool> Interpreter<'a, TIERED> {
    pub fn new(program: &'a Program) -> Self {
        let n = program.functions.len();
        Interpreter {
            program,
            calls: vec![0; n],
            loops: vec![0; n],
            compiled: (0..n).map(|_| None).collect(),
            compiled_loops: HashMap::new(),
        }
    }

    pub fn call(&mut self, vm: &mut Vm, func: usize, args: &[i64]) -> Result<i64, Trap> {
        let mut regs = [0i64; NUM_REGS];
        regs[..args.len()].copy_from_slice(args);
        if TIERED {
            self.calls[func] += 1;
            if self.compiled[func].is_none() && self.calls[func] >= HOT_CALLS {
                self.compiled[func] = Some(Compiled::new(self.program, func, None));
            }
            if let Some(code) = &self.compiled[func] {
                return code.run(vm, &regs);
            }
        }
        if vm.depth >= MAX_DEPTH {
            return Err(Trap::StackOverflow);
        }
        vm.depth += 1;
        let result = self.execute(vm, func, regs);
        vm.depth -= 1;
        result
    }

    fn execute(&mut self, vm: &mut Vm, func: usize, mut regs: [i64; NUM_REGS]) -> Result<i64, Trap> {
        let code = &self.program.functions[func].code;
        let mut pc = 0;
        macro_rules! reg {
            ($r:expr) => {
                regs[$r as usize & (NUM_REGS - 1)]
            };
        }
        macro_rules! src {
            ($s:expr) => {
                match $s {
                    Src::Reg(r) => reg!(r),
                    Src::Imm(value) => value,
                }
            };
        }
        macro_rules! jump {
            ($target:expr) => {{
                let target = $target;
                if TIERED && target < pc {
                    self.loops[func] += 1;
                    if self.loops[func] >= HOT_LOOPS {
                        return self.enter_loop(vm, func, target, &regs);
                    }
                }
                pc = target;
            }};
        }
        loop {
            let inst = code[pc];
            pc += 1;
            match inst {
                Inst::Nop => {}
                Inst::Const(d, value) => reg!(d) = value,
                Inst::Mov(d, a) => reg!(d) = reg!(a),
                Inst::Bin(op, d, a, b) => reg!(d) = eval_bin(op, reg!(a), src!(b))?,
                Inst::Cmp(cond, d, a, b) => reg!(d) = eval_cond(cond, reg!(a), src!(b)) as i64,
                Inst::Jump(target) => jump!(target),
                Inst::Branch(cond, a, b, target) => {
                    if eval_cond(cond, reg!(a), src!(b)) {
                        jump!(target)
                    }
                }
                Inst::Load(d, a) => reg!(d) = *vm.memory.get(reg!(a) as usize).ok_or(Trap::OutOfBounds)?,
                Inst::Store(a, s) => *vm.memory.get_mut(reg!(a) as usize).ok_or(Trap::OutOfBounds)? = reg!(s),
                Inst::Call { dest, func, args, nargs } => {
                    let args = args.map(|r| reg!(r));
                    reg!(dest) = self.call(vm, func, &args[..nargs as usize])?;
                }
                Inst::Ret(a) => return Ok(reg!(a)),
                Inst::Print(a) => vm.print(reg!(a)),
            }
        }
    }

    /// On-stack replacement: finishes the current call in compiled code,
    /// entering it at the loop header the interpreter was about to jump to.
    #[cold]
    fn enter_loop(&mut self, vm: &mut Vm, func: usize, target: usize, regs: &[i64; NUM_REGS]) -> Result<i64, Trap> {
        let program = self.program;
        let code = self.compiled_loops.entry((func, target)).or_insert_with(|| Compiled::new(program, func, Some(target)));
        // The compiled frame replaces this one, and counts itself.
        vm.depth -= 1;
        let result = code.run(vm, regs);
        vm.depth += 1;
        result
    }
}
