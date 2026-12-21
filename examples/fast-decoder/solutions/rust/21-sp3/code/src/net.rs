//! Ethernet, IPv4 and UDP headers.

pub const ETHERTYPE_IPV4: u16 = 0x0800;
const ETHERTYPE_VLAN: u16 = 0x8100;
const PROTO_UDP: u8 = 17;

fn be16(b: &[u8], at: usize) -> u16 {
    u16::from_be_bytes([b[at], b[at + 1]])
}

pub struct Frame<'a> {
    pub dst: [u8; 6],
    pub src: [u8; 6],
    pub vlan: Option<u16>,
    pub ethertype: u16,
    pub payload: &'a [u8],
}

pub fn ethernet(data: &[u8]) -> Option<Frame<'_>> {
    if data.len() < 14 {
        return None;
    }
    let mut ethertype = be16(data, 12);
    let mut offset = 14;
    let mut vlan = None;
    if ethertype == ETHERTYPE_VLAN {
        if data.len() < 18 {
            return None;
        }
        vlan = Some(be16(data, 14) & 0x0fff); // low 12 bits of the TCI
        ethertype = be16(data, 16);
        offset = 18;
    }
    Some(Frame {
        dst: data[0..6].try_into().unwrap(),
        src: data[6..12].try_into().unwrap(),
        vlan,
        ethertype,
        payload: &data[offset..],
    })
}

pub fn mac(m: &[u8; 6]) -> String {
    m.iter().map(|b| format!("{b:02x}")).collect::<Vec<_>>().join(":")
}

pub struct Ipv4<'a> {
    pub src: [u8; 4],
    pub dst: [u8; 4],
    pub protocol: u8,
    pub ttl: u8,
    pub total_length: u16,
    pub payload: &'a [u8],
}

pub fn ipv4(data: &[u8]) -> Option<Ipv4<'_>> {
    if data.len() < 20 || data[0] >> 4 != 4 {
        return None;
    }
    let header_len = (data[0] & 0x0f) as usize * 4;
    let total_length = be16(data, 2);
    // Frames shorter than 60 bytes are padded: trust the total length, not the frame size.
    let end = (total_length as usize).min(data.len());
    if header_len < 20 || header_len > end {
        return None;
    }
    Some(Ipv4 {
        src: data[12..16].try_into().unwrap(),
        dst: data[16..20].try_into().unwrap(),
        protocol: data[9],
        ttl: data[8],
        total_length,
        payload: &data[header_len..end],
    })
}

pub fn ip(a: &[u8; 4]) -> String {
    format!("{}.{}.{}.{}", a[0], a[1], a[2], a[3])
}

pub struct Udp<'a> {
    pub src_port: u16,
    pub dst_port: u16,
    pub payload: &'a [u8],
}

pub fn udp<'a>(packet: &Ipv4<'a>) -> Option<Udp<'a>> {
    let data = packet.payload;
    if packet.protocol != PROTO_UDP || data.len() < 8 {
        return None;
    }
    let length = (be16(data, 4) as usize).clamp(8, data.len());
    Some(Udp { src_port: be16(data, 0), dst_port: be16(data, 2), payload: &data[8..length] })
}

/// Every UDP datagram in a capture, with its 1-based record number.
pub struct Datagram<'a> {
    pub index: usize,
    pub ip: Ipv4<'a>,
    pub udp: Udp<'a>,
}

pub fn datagrams(records: &[crate::pcap::Record]) -> Vec<Datagram<'_>> {
    let mut out = Vec::new();
    for (i, record) in records.iter().enumerate() {
        let Some(frame) = ethernet(&record.data) else { continue };
        if frame.ethertype != ETHERTYPE_IPV4 {
            continue;
        }
        let Some(ip) = ipv4(frame.payload) else { continue };
        let Some(udp) = udp(&ip) else { continue };
        out.push(Datagram { index: i + 1, ip, udp });
    }
    out
}
