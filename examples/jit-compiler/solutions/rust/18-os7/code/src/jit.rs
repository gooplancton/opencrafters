//! The compiler driver: picks registers and walks the bytecode, leaving the
//! machine code to the `Asm` of the current architecture.

#[cfg(target_arch = "aarch64")]
use crate::aarch64::{Asm, ALLOCATABLE};
use crate::exec_mem::ExecMem;
use crate::opt::{defined, for_each_use, jump_targets, live_before, optimize, RegSet};
use crate::program::{Inst, Program, Src, Trap, NUM_REGS};
use crate::vm::Vm;
#[cfg(target_arch = "x86_64")]
use crate::x86_64::{Asm, ALLOCATABLE};

/// Where a bytecode register lives while its function runs.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Loc {
    Reg(u8),
    Slot(u8),
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Operand {
    Loc(Loc),
    Imm(i64),
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Label(pub usize);

pub struct Frame {
    pub locs: [Loc; NUM_REGS],
    /// Machine registers to save and restore.
    pub saved: Vec<u8>,
    pub slots: u8,
}

/// Positions of labels in the code, shared by both assemblers.
#[derive(Default)]
pub struct Labels(Vec<Option<usize>>);

impl Labels {
    pub fn create(&mut self) -> Label {
        self.0.push(None);
        Label(self.0.len() - 1)
    }

    pub fn bind(&mut self, label: Label, position: usize) {
        self.0[label.0] = Some(position);
    }

    pub fn position(&self, label: Label) -> usize {
        self.0[label.0].expect("unbound label")
    }
}

/// Labels compiled code jumps to when it traps.
pub struct Traps {
    pub division: Label,
    pub bounds: Label,
    pub overflow: Label,
}

type Entry = extern "C" fn(*mut Vm, *const i64) -> i64;

pub struct Compiled {
    memory: ExecMem,
}

impl Compiled {
    /// Compiles `func` and everything it can call. With `at: Some(pc)`, the
    /// code is entered at that instruction, with the registers of a call that
    /// is already running in the interpreter.
    pub fn new(program: &Program, func: usize, at: Option<usize>) -> Compiled {
        let mut reachable = vec![func];
        let mut next = 0;
        while next < reachable.len() {
            for inst in &program.functions[reachable[next]].code {
                if let Inst::Call { func, .. } = *inst {
                    if !reachable.contains(&func) {
                        reachable.push(func);
                    }
                }
            }
            next += 1;
        }

        let mut asm = Asm::default();
        let func_labels: Vec<Label> = program.functions.iter().map(|_| asm.labels.create()).collect();
        let traps = Traps { division: asm.labels.create(), bounds: asm.labels.create(), overflow: asm.labels.create() };
        let exit = asm.labels.create();
        let resume = asm.labels.create();

        let mut bodies: Vec<Option<(Vec<Inst>, Vec<RegSet>)>> = program.functions.iter().map(|_| None).collect();
        for &f in &reachable {
            let mut code = program.functions[f].code.clone();
            if let (true, Some(pc)) = (f == func, at) {
                // Constant propagation must not look past the point where we
                // enter: it's always a jump target, so it doesn't.
                debug_assert!(jump_targets(&code)[pc]);
            }
            optimize(&mut code);
            let live = live_before(&code);
            bodies[f] = Some((code, live));
        }

        asm.entry(if at.is_some() { resume } else { func_labels[func] }, exit);
        for &f in &reachable {
            let (code, live) = bodies[f].as_ref().unwrap();
            let frame = allocate(code);
            let labels: Vec<Label> = code.iter().map(|_| asm.labels.create()).collect();

            asm.bind(func_labels[f]);
            asm.prologue(&frame, traps.overflow);
            for (r, &loc) in frame.locs.iter().enumerate().filter(|(r, _)| live[0] & (1 << r) != 0) {
                if r < 4 {
                    asm.receive_arg(loc, r);
                } else {
                    asm.constant(loc, 0);
                }
            }

            for (i, inst) in code.iter().enumerate() {
                asm.bind(labels[i]);
                let loc = |r: u8| frame.locs[r as usize];
                let operand = |src: Src| match src {
                    Src::Reg(r) => Operand::Loc(loc(r)),
                    Src::Imm(v) => Operand::Imm(v),
                };
                match *inst {
                    Inst::Nop => {}
                    Inst::Const(d, value) => asm.constant(loc(d), value),
                    Inst::Mov(d, a) => asm.mov(loc(d), loc(a)),
                    Inst::Bin(op, d, a, b) => asm.bin(op, loc(d), loc(a), operand(b), traps.division),
                    Inst::Cmp(cond, d, a, b) => asm.compare(cond, loc(d), loc(a), operand(b)),
                    Inst::Jump(t) => asm.jump(labels[t]),
                    Inst::Branch(cond, a, b, t) => asm.branch(cond, loc(a), operand(b), labels[t]),
                    Inst::Load(d, a) => asm.load(loc(d), loc(a), traps.bounds),
                    Inst::Store(a, s) => asm.store(loc(a), loc(s), traps.bounds),
                    Inst::Call { dest, func, args, nargs } => {
                        let needed = bodies[func].as_ref().unwrap().1[0];
                        for r in (0..4).filter(|r| needed & (1 << r) != 0) {
                            let arg = if r < nargs as usize { Operand::Loc(loc(args[r])) } else { Operand::Imm(0) };
                            asm.pass_arg(r, arg);
                        }
                        asm.call(func_labels[func]);
                        asm.take_result(loc(dest));
                    }
                    Inst::Ret(a) => asm.ret(&frame, loc(a)),
                    Inst::Print(a) => asm.print(loc(a)),
                }
            }

            if let (true, Some(pc)) = (f == func, at) {
                asm.bind(resume);
                asm.prologue(&frame, traps.overflow);
                for (r, &loc) in frame.locs.iter().enumerate().filter(|(r, _)| live[pc] & (1 << r) != 0) {
                    asm.receive_from_array(loc, r);
                }
                asm.jump(labels[pc]);
            }
        }
        for (label, trap) in [(traps.division, Trap::DivisionByZero), (traps.bounds, Trap::OutOfBounds), (traps.overflow, Trap::StackOverflow)] {
            asm.bind(label);
            asm.trap(trap, exit);
        }
        let code = asm.finish();
        if std::env::var_os("JIT_DUMP").is_some() {
            // objdump -D -b binary -M intel -m i386:x86-64 (or -m aarch64) jit.bin
            std::fs::write("jit.bin", &code).expect("could not write jit.bin");
        }
        Compiled { memory: ExecMem::new(&code) }
    }

    pub fn run(&self, vm: &mut Vm, regs: &[i64; NUM_REGS]) -> Result<i64, Trap> {
        vm.trap = 0;
        // Sound as long as the generated code follows the C calling convention.
        let entry: Entry = unsafe { std::mem::transmute(self.memory.ptr()) };
        let result = entry(vm, regs.as_ptr());
        match Trap::from_code(vm.trap) {
            Some(trap) => Err(trap),
            None => Ok(result),
        }
    }
}

/// Gives machine registers to the bytecode registers that are used the most,
/// counting instructions in loops ten times per nesting level.
fn allocate(code: &[Inst]) -> Frame {
    let mut depth = vec![0u32; code.len()];
    for (i, inst) in code.iter().enumerate() {
        if let Inst::Jump(t) | Inst::Branch(.., t) = *inst {
            if t <= i {
                depth[t..=i].iter_mut().for_each(|d| *d += 1);
            }
        }
    }
    let mut weights = [0u64; NUM_REGS];
    for (inst, depth) in code.iter().zip(depth) {
        let weight = 10u64.pow(depth.min(8));
        for_each_use(inst, |r| weights[r as usize] += weight);
        if let Some(d) = defined(inst) {
            weights[d as usize] += weight;
        }
    }
    let mut order: Vec<usize> = (0..NUM_REGS).filter(|&r| weights[r] > 0).collect();
    order.sort_by_key(|&r| std::cmp::Reverse(weights[r]));

    let mut frame = Frame { locs: [Loc::Slot(0); NUM_REGS], saved: Vec::new(), slots: 0 };
    for (i, r) in order.into_iter().enumerate() {
        frame.locs[r] = match ALLOCATABLE.get(i) {
            Some(&machine_reg) => {
                frame.saved.push(machine_reg);
                Loc::Reg(machine_reg)
            }
            None => {
                frame.slots += 1;
                Loc::Slot(frame.slots - 1)
            }
        };
    }
    frame
}
