//! FAST XML templates: a small XML parser and the template model.

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Kind {
    UInt32,
    Int32,
    UInt64,
    Int64,
    Str,
    Decimal,
}

impl Kind {
    fn from_tag(tag: &str) -> Option<Kind> {
        Some(match tag {
            "uInt32" => Kind::UInt32,
            "int32" => Kind::Int32,
            "uInt64" => Kind::UInt64,
            "int64" => Kind::Int64,
            "string" => Kind::Str,
            "decimal" => Kind::Decimal,
            _ => return None,
        })
    }

    pub fn tag(self) -> &'static str {
        match self {
            Kind::UInt32 => "uInt32",
            Kind::Int32 => "int32",
            Kind::UInt64 => "uInt64",
            Kind::Int64 => "int64",
            Kind::Str => "string",
            Kind::Decimal => "decimal",
        }
    }

    pub fn is_unsigned(self) -> bool {
        matches!(self, Kind::UInt32 | Kind::UInt64)
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Value {
    Int(i128),
    Str(String),
    Decimal(i128, i128), // exponent, mantissa
}

#[derive(Clone, Debug, PartialEq)]
pub enum OpKind {
    None,
    Constant,
    Default,
    Copy,
    Increment,
    Delta,
}

#[derive(Clone, Debug)]
pub struct Field {
    pub name: String,
    pub id: u32,
    pub kind: Kind,
    pub optional: bool,
    pub op: OpKind,
    /// The operator's value attribute: constant, default or initial value.
    pub op_value: Option<Value>,
}

impl Field {
    /// Whether this field uses a bit of the presence map.
    pub fn uses_pmap_bit(&self) -> bool {
        match self.op {
            OpKind::Default | OpKind::Copy | OpKind::Increment => true,
            OpKind::Constant => self.optional,
            OpKind::None | OpKind::Delta => false,
        }
    }
}

#[derive(Clone, Debug)]
pub enum Instruction {
    Field(Field),
    Sequence { length_id: u32, fields: Vec<Field> },
}

#[derive(Clone, Debug)]
pub struct Template {
    pub id: u32,
    pub name: String,
    pub instructions: Vec<Instruction>,
}

// ---------------------------------------------------------------- XML

#[derive(Debug)]
struct Element {
    name: String,
    attrs: Vec<(String, String)>,
    children: Vec<Element>,
}

impl Element {
    fn attr(&self, name: &str) -> Option<&str> {
        self.attrs.iter().find(|(k, _)| k == name).map(|(_, v)| v.as_str())
    }

    fn required(&self, name: &str) -> Result<&str, String> {
        self.attr(name).ok_or_else(|| format!("<{}> is missing the {name} attribute", self.name))
    }
}

/// Parses the XML subset used by FAST templates: elements and double- or
/// single-quoted attributes. Declarations, comments and text are skipped.
fn parse_xml(src: &str) -> Result<Element, String> {
    let mut stack: Vec<Element> = vec![Element { name: String::new(), attrs: vec![], children: vec![] }];
    let mut rest = src;
    while let Some(start) = rest.find('<') {
        rest = &rest[start..];
        if rest.starts_with("<?") || rest.starts_with("<!--") {
            let end = if rest.starts_with("<?") { "?>" } else { "-->" };
            let close = rest.find(end).ok_or("unterminated XML declaration or comment")?;
            rest = &rest[close + end.len()..];
            continue;
        }
        let close = rest.find('>').ok_or("unterminated XML tag")?;
        let tag = &rest[1..close];
        rest = &rest[close + 1..];

        if let Some(name) = tag.strip_prefix('/') {
            let element = stack.pop().ok_or("unbalanced XML")?;
            if element.name != name.trim() {
                return Err(format!("expected </{}>, found </{}>", element.name, name.trim()));
            }
            stack.last_mut().ok_or("unbalanced XML")?.children.push(element);
            continue;
        }
        let self_closing = tag.ends_with('/');
        let tag = tag.trim_end_matches('/');
        let mut parts = tag.trim().splitn(2, char::is_whitespace);
        let name = parts.next().unwrap_or_default().to_string();
        let element = Element { name, attrs: parse_attrs(parts.next().unwrap_or(""))?, children: vec![] };
        if self_closing {
            stack.last_mut().ok_or("unbalanced XML")?.children.push(element);
        } else {
            stack.push(element);
        }
    }
    let mut root = stack.pop().ok_or("unbalanced XML")?;
    if !stack.is_empty() {
        return Err(format!("unclosed <{}>", root.name));
    }
    root.children.pop().ok_or_else(|| "empty XML document".to_string())
}

fn parse_attrs(mut s: &str) -> Result<Vec<(String, String)>, String> {
    let mut attrs = Vec::new();
    loop {
        s = s.trim_start();
        if s.is_empty() {
            return Ok(attrs);
        }
        let eq = s.find('=').ok_or_else(|| format!("malformed attribute in {s:?}"))?;
        let key = s[..eq].trim().to_string();
        let after = s[eq + 1..].trim_start();
        let quote = after.chars().next().ok_or("missing attribute value")?;
        if quote != '"' && quote != '\'' {
            return Err(format!("attribute {key} must be quoted"));
        }
        let end = after[1..].find(quote).ok_or("unterminated attribute value")?;
        attrs.push((key, after[1..1 + end].to_string()));
        s = &after[end + 2..];
    }
}

// ---------------------------------------------------------------- templates

pub fn parse(src: &str) -> Result<Vec<Template>, String> {
    let root = parse_xml(src)?;
    if root.name != "templates" {
        return Err(format!("expected <templates>, found <{}>", root.name));
    }
    let mut templates = Vec::new();
    for t in root.children.iter().filter(|e| e.name == "template") {
        let mut instructions = Vec::new();
        for child in &t.children {
            if child.name == "sequence" {
                let length = child.children.iter().find(|e| e.name == "length").ok_or("<sequence> without <length>")?;
                let fields = child
                    .children
                    .iter()
                    .filter(|e| e.name != "length")
                    .map(parse_field)
                    .collect::<Result<_, _>>()?;
                instructions.push(Instruction::Sequence { length_id: parse_id(length)?, fields });
            } else {
                instructions.push(Instruction::Field(parse_field(child)?));
            }
        }
        templates.push(Template { id: parse_id(t)?, name: t.required("name")?.to_string(), instructions });
    }
    Ok(templates)
}

fn parse_id(e: &Element) -> Result<u32, String> {
    e.required("id")?.parse().map_err(|_| format!("<{}> has an invalid id", e.name))
}

fn parse_field(e: &Element) -> Result<Field, String> {
    let kind = Kind::from_tag(&e.name).ok_or_else(|| format!("unsupported field type <{}>", e.name))?;
    let (op, op_value) = match e.children.first() {
        None => (OpKind::None, None),
        Some(op) => {
            let kind_of_op = match op.name.as_str() {
                "constant" => OpKind::Constant,
                "default" => OpKind::Default,
                "copy" => OpKind::Copy,
                "increment" => OpKind::Increment,
                "delta" => OpKind::Delta,
                other => return Err(format!("unsupported operator <{other}>")),
            };
            let value = op.attr("value").map(|v| parse_value(kind, v)).transpose()?;
            (kind_of_op, value)
        }
    };
    Ok(Field {
        name: e.required("name")?.to_string(),
        id: parse_id(e)?,
        kind,
        optional: e.attr("presence") == Some("optional"),
        op,
        op_value,
    })
}

fn parse_value(kind: Kind, v: &str) -> Result<Value, String> {
    match kind {
        Kind::Str => Ok(Value::Str(v.to_string())),
        Kind::Decimal => Err("operators on decimals are not supported".into()),
        _ => v.parse().map(Value::Int).map_err(|_| format!("invalid integer {v:?}")),
    }
}
