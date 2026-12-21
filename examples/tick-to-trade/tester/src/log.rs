const YELLOW: &str = "\x1b[33m";
const BLUE: &str = "\x1b[94m";
const GREEN: &str = "\x1b[92m";
const RED: &str = "\x1b[91m";
const RESET: &str = "\x1b[0m";

/// Logs in the style of CodeCrafters' tester-utils.
pub struct Logger {
    prefix: String,
}

impl Logger {
    pub fn new(prefix: &str) -> Logger {
        Logger { prefix: prefix.to_string() }
    }

    fn log(&self, color: &str, msg: &str) {
        for line in msg.lines() {
            if color.is_empty() {
                println!("{YELLOW}[{}]{RESET} {line}", self.prefix);
            } else {
                println!("{YELLOW}[{}]{RESET} {color}{line}{RESET}", self.prefix);
            }
        }
    }

    pub fn info(&self, msg: &str) {
        self.log(BLUE, msg)
    }
    pub fn success(&self, msg: &str) {
        self.log(GREEN, msg)
    }
    pub fn error(&self, msg: &str) {
        self.log(RED, msg)
    }
    pub fn plain(&self, msg: &str) {
        self.log("", msg)
    }
    pub fn program(line: &str) {
        println!("{YELLOW}[your_program]{RESET} {line}");
    }
}
