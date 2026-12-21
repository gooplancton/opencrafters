In this stage, you'll handle Ethernet frames that carry an 802.1Q **VLAN tag**.

### VLAN tags

Networks are often split into virtual LANs, and frames on a trunk link carry a 4-byte tag between the source MAC and the EtherType:

| Offset | Size | Field       | Meaning                                       |
|--------|------|-------------|-----------------------------------------------|
| 0      | 6    | destination |                                               |
| 6      | 6    | source      |                                               |
| 12     | 2    | TPID        | `0x8100`: this frame is tagged                |
| 14     | 2    | TCI         | 3 bits priority, 1 bit DEI, **12 bits VLAN ID** |
| 16     | 2    | EtherType   | the type of the payload                       |
| 18     | …    | payload     |                                               |

When the EtherType field contains `0x8100`, read the tag and then the real EtherType 4 bytes later. The VLAN ID is the low 12 bits of the TCI: ignore the priority and DEI bits.

### Tests

The tester will run the `frames` command on captures where some frames are tagged:

```bash
$ ./your_program.sh frames capture.pcap
#1 00:1b:21:3a:4f:10 -> 01:00:5e:0a:01:02 vlan=100 type=0x0800
#2 00:1b:21:3a:4f:10 -> ff:ff:ff:ff:ff:ff type=0x0806
```

For tagged frames, print `vlan=<id>` before the type, and print the **inner** EtherType.

### Notes

- Keep track of where the payload starts (offset 14 or 18): the next stages decode it.
