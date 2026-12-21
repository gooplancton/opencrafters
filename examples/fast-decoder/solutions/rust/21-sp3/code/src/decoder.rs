//! Decodes FAST messages using templates, operators and the dictionary.

use std::collections::HashMap;

use crate::fast::{PresenceMap, Reader};
use crate::templates::{Field, Instruction, Kind, OpKind, Template, Value};

/// Previous values, keyed by field name. A missing key is "undefined";
/// `Some(None)` is "empty" (the previous value was null).
#[derive(Default)]
pub struct Dictionary {
    values: HashMap<String, Option<Value>>,
    template_id: Option<u32>,
}

pub struct Message {
    pub template_id: u32,
    pub fields: Vec<(u32, String)>,
}

pub fn decode_message(
    reader: &mut Reader,
    templates: &HashMap<u32, Template>,
    dict: &mut Dictionary,
) -> Result<Message, String> {
    let mut pmap = reader.pmap()?;
    // The template identifier uses the copy operator.
    let template_id = if pmap.next_bit() {
        reader.uint()? as u32
    } else {
        dict.template_id.ok_or("missing template identifier")?
    };
    dict.template_id = Some(template_id);
    let template = templates.get(&template_id).ok_or_else(|| format!("unknown template {template_id}"))?;

    let mut fields = Vec::new();
    for instruction in &template.instructions {
        match instruction {
            Instruction::Field(field) => {
                if let Some(value) = decode_field(field, &mut pmap, reader, dict)? {
                    fields.push((field.id, format_value(&value)));
                }
            }
            Instruction::Sequence { length_id, fields: entry_fields } => {
                let length = reader.uint()?;
                fields.push((*length_id, length.to_string()));
                let needs_pmap = entry_fields.iter().any(Field::uses_pmap_bit);
                for _ in 0..length {
                    let mut entry_pmap = if needs_pmap { reader.pmap()? } else { PresenceMap::empty() };
                    for field in entry_fields {
                        if let Some(value) = decode_field(field, &mut entry_pmap, reader, dict)? {
                            fields.push((field.id, format_value(&value)));
                        }
                    }
                }
            }
        }
    }
    Ok(Message { template_id, fields })
}

fn read_value(field: &Field, reader: &mut Reader) -> Result<Option<Value>, String> {
    Ok(match field.kind {
        Kind::Str => reader.ascii(field.optional)?.map(Value::Str),
        Kind::Decimal => {
            let exponent = if field.optional { reader.nullable_int()? } else { Some(reader.int()?) };
            match exponent {
                None => None,
                Some(exponent) => Some(Value::Decimal(exponent, reader.int()?)),
            }
        }
        kind if kind.is_unsigned() => {
            if field.optional { reader.nullable_uint()? } else { Some(reader.uint()?) }.map(Value::Int)
        }
        _ => if field.optional { reader.nullable_int()? } else { Some(reader.int()?) }.map(Value::Int),
    })
}

fn decode_field(
    field: &Field,
    pmap: &mut PresenceMap,
    reader: &mut Reader,
    dict: &mut Dictionary,
) -> Result<Option<Value>, String> {
    let missing = || format!("mandatory field {} has no previous value", field.name);
    match field.op {
        OpKind::None => read_value(field, reader),
        OpKind::Constant => Ok(if !field.optional || pmap.next_bit() { field.op_value.clone() } else { None }),
        OpKind::Default => {
            if pmap.next_bit() { read_value(field, reader) } else { Ok(field.op_value.clone()) }
        }
        OpKind::Copy | OpKind::Increment => {
            let value = if pmap.next_bit() {
                read_value(field, reader)?
            } else {
                match dict.values.get(&field.name) {
                    Some(None) => None, // empty
                    Some(Some(previous)) => match (&field.op, previous) {
                        (OpKind::Increment, Value::Int(v)) => Some(Value::Int(v + 1)),
                        _ => Some(previous.clone()),
                    },
                    None => {
                        if field.op_value.is_none() && !field.optional {
                            return Err(missing());
                        }
                        field.op_value.clone()
                    }
                }
            };
            dict.values.insert(field.name.clone(), value.clone());
            Ok(value)
        }
        OpKind::Delta => {
            let delta = if field.optional { reader.nullable_int()? } else { Some(reader.int()?) };
            let Some(delta) = delta else { return Ok(None) }; // null: dictionary unchanged
            let base = match dict.values.get(&field.name) {
                Some(Some(Value::Int(v))) => *v,
                _ => match &field.op_value {
                    Some(Value::Int(v)) => *v,
                    _ => 0,
                },
            };
            let value = Value::Int(base + delta);
            dict.values.insert(field.name.clone(), Some(value.clone()));
            Ok(Some(value))
        }
    }
}

pub fn format_value(value: &Value) -> String {
    match value {
        Value::Int(v) => v.to_string(),
        Value::Str(s) => s.clone(),
        Value::Decimal(exponent, mantissa) => format_decimal(*exponent, *mantissa),
    }
}

/// mantissa × 10^exponent as a plain decimal number without trailing zeros.
pub fn format_decimal(exponent: i128, mantissa: i128) -> String {
    if mantissa == 0 {
        return "0".into();
    }
    let sign = if mantissa < 0 { "-" } else { "" };
    let digits = mantissa.unsigned_abs().to_string();
    if exponent >= 0 {
        return format!("{sign}{digits}{}", "0".repeat(exponent as usize));
    }
    let scale = (-exponent) as usize;
    let digits = format!("{digits:0>width$}", width = scale + 1);
    let (integer, fraction) = digits.split_at(digits.len() - scale);
    let fraction = fraction.trim_end_matches('0');
    if fraction.is_empty() { format!("{sign}{integer}") } else { format!("{sign}{integer}.{fraction}") }
}
