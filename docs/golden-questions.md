# Golden Questions

The acceptance set for `bmc-spec`. Each question was answered by running
the skill's commands by hand against the documents and repositories the
tool fetched, and the answer was checked against the document. A release
is checked against this list; a contributor changing extraction, search,
tables, schema reading or Code Trees can re-run the affected rows.

The Document column names the catalog id and version each answer was
checked against (`-` for code-only questions); `catalog --table --golden
docs/golden-questions.md` reads it to mark those documents Verified.
Page numbers are physical PDF pages as `page` prints them; an RFC (a
text version) is located by section and by the file's line numbers as
`page --lines` prints them. Where a document's text layer is defective
the row says so; that is a property of the document, not of the tool.

Rows G25 to G80 were added in M8 and G81 to G100 in M10, one per
document that had none, in catalog order. Rows G101 onwards were appended
as they were written: the two Redfish bundles in M9, then one per later
catalog addition. Ids follow file order. The answer
column records the identifying values (codes, offsets, names) from these
open documents on purpose, so that a re-run can be checked without the
PDF at hand; prose is paraphrased, not copied, while registry message
strings (DSP2065 and the like) are quoted verbatim, since the exact text
is what a client matches on. A document whose Latest is gated is verified
on its newest open version and the row says so.

## Documents

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G1 | Get Device ID: NetFn, command code, response fields | IPMI 2.0 rev 1.1; IPMI-UPDATE 2.0 rev 1.1 Errata 7 | IPMI 2.0 rev 1.1, section 20.1, PDF page 270; Appendix G, page 613 | `find IPMI "Get Device ID"`, `page IPMI 270`, `table IPMI --page 613` |
| G2 | Sensor type codes for Temperature, Voltage, Fan | IPMI 2.0 rev 1.1; IPMI-UPDATE 2.0 rev 1.1 Errata 7 | IPMI 2.0 rev 1.1, section 42.2, Sensor Type Codes table, page 531 | `table IPMI --page 531` (one Logical Table over pages 531-544) |
| G3 | Completion codes C1h, C7h, CCh | IPMI 2.0 rev 1.1; IPMI-UPDATE 2.0 rev 1.1 Errata 7 | IPMI 2.0 rev 1.1, section 5.2, page 70 | `page IPMI 70` |
| G4 | The BMC's default IPMB slave address | IPMI 2.0 rev 1.1; IPMI-UPDATE 2.0 rev 1.1 Errata 7 | IPMI 2.0 rev 1.1, sections 7.3 and 7.4, pages 97-99 (the IPMB document does not state it) | `find IPMI "20h"` |
| G5 | Get SEL Entry: command and NetFn | IPMI 2.0 rev 1.1; IPMI-UPDATE 2.0 rev 1.1 Errata 7 | IPMI 2.0 rev 1.1, section 31.5, page 450; Appendix G, page 615 | `section IPMI 31.5` |
| G6 | DCMI Group Extension id and Get DCMI Capabilities Info code | DCMI 1.5 | DCMI 1.5, section 6.1.1, Table 6-2, page 26 | `find DCMI "Group Extension"` |
| G7 | DCMI Get Power Reading / Get Power Limit / Set Power Limit codes | DCMI 1.5 | DCMI 1.5, section 6 command table, page 25; Tables 6-16 to 6-18, pages 42-44 | `table DCMI --page 25` |
| G8 | MCTP packet header byte by byte | DSP0236 1.4.0 | DSP0236 1.4.0, section 8.2, Table 1 and Figure 4, pages 25-27 | `page DSP0236 25 --to 27`, `render DSP0236 --page 25` (Figure 4 is a box-only diagram) |
| G9 | MCTP message type values for PLDM, NVMe-MI, SPDM | DSP0239 1.12.0 | DSP0239 1.12.0, section 7, Table 1, pages 13-14 (page 13 extracts without layout: an emoji in a NOTE) | `table DSP0239 --page 13` (one Logical Table over pages 13-14, drawn as cell boxes), `page DSP0239 13 --to 14` |
| G10 | SMBus command code carrying MCTP | DSP0237 1.2.0 | DSP0237 1.2.0, section 6.3, page 12 | `find DSP0237 "command code"` |
| G11 | PLDM message header layout | DSP0240 1.2.1 | DSP0240 1.2.1, section 8.1, Figure 1 and Table 4, pages 25-27 | `page DSP0240 25 --to 27` |
| G12 | PLDM type numbers | DSP0245 1.4.0 | DSP0245 1.4.0, section 8, Table 1 (written in binary) | `find DSP0245 "PLDM Types"`, `table DSP0245 --page 11` (cell boxes) |
| G13 | GetPDR request fields and command code | DSP0248 1.4.0 | DSP0248 1.4.0, section 30.2.1, Table 87, pages 171-172; Table 95, page 189 | `table DSP0248 --page 172` (joins pages 171-172) |
| G14 | RequestUpdate request fields | DSP0267 1.3.0 | DSP0267 1.3.0 (two fields more than 1.1.0), section 10 command tables | `find DSP0267 RequestUpdate`, `table` on the hit page |
| G15 | GetSensorReading response, spec and code | DSP0248 1.4.0 | DSP0248 1.4.0 Table 32, page 102 (the response blocks on pages 102-103 print `table: -`); libpldm `decode_get_sensor_reading_resp`; pldm `platform-mc` | the two-part workflow |
| G16 | SPDM request and response codes for GET_VERSION, GET_CAPABILITIES, NEGOTIATE_ALGORITHMS | DSP0274 1.4.1 | DSP0274 1.4.1, Tables 4 and 5, pages 39-42 | `table DSP0274 --page 39` (Table 4, pages 39-41) and `table DSP0274 --page 42` (Table 5, pages 41-43); both drawn as cell boxes |
| G17 | Values of Chassis.PowerState | DSP8010 2026.2 | DSP8010 2026.2, `Chassis.v1_29_0.json` referring to `Resource.json#/definitions/PowerState`: seven values | `schema DSP8010 Chassis --property PowerState` |
| G18 | Creating a Redfish session and authenticating later requests | DSP0266 1.25.0 | DSP0266 1.25.0, sections 13.3.4.1 and 13.3.4.2, pages 188-190 | `section DSP0266 13.3.4` |
| G19 | NVMe-MI opcodes of Read NVMe-MI Data Structure, NVM Subsystem Health Status Poll, Controller Health Status Poll | NVME-MI 2.1 | NVMe-MI 2.1, section 5, Figure 68, page 92 | `find NVME-MI "Opcode"` |
| G20 | What LTPI is in DC-SCM 2.x | DC-SCM Rev 2.1 Ver 1.1 | DC-SCM Rev 2.1 Ver 1.1, LTPI section; the signal details are in the separate LTPI specification, which the catalog does not hold | `find DC-SCM LTPI`, `render` (DC-SCM tables are images) |
| G21 | I2C speed modes and maximum bit rates | UM10204 Rev. 7.0 | UM10204 Rev. 7.0, section 5, page 33 | `section UM10204 "Bus speeds"` |

## IPMB and FRU

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G25 | IPMB request and response message layout | IPMB 1.0 | IPMB 1.0, section 2.11.1, Figure 2-2, PDF page 25 (printed 19): request rsSA, netFn (even)/rsLUN, checksum, rqSA, rqSeq/rqLUN, cmd, data bytes, checksum; response rqSA, netFn (odd)/rqLUN, checksum, rsSA, rqSeq/rsLUN, cmd, completion code, response data, checksum; checksums are 2's complement (page 10) | `section IPMB "Message Transaction"` (the IPMB bookmarks carry no section numbers), `find IPMB rqSeq`, `render IPMB --page 25` (the format is a figure) |
| G26 | FRU Common Header layout | IPMI-FRU 1.0 rev 1.3 | IPMI-FRU 1.0 rev 1.3, section 8, Table 8-1, PDF page 11 (printed 5): format version (1h), then starting offsets in multiples of 8 bytes for the Internal Use, Chassis Info, Board, Product Info and MultiRecord areas (00h = absent), a pad byte and a zero checksum; eight bytes in all | `section IPMI-FRU 8`, `table IPMI-FRU --page 11` |

## eSPI, LPC and PWM fans

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G27 | eSPI channel numbers and what each carries | ESPI 1.6 | eSPI 1.6, section 2.2, Figure 9, page 18: channel 0 peripheral (host bridge to endpoint), channel 1 virtual wires (tunneled sideband pins), channel 2 out-of-band tunneled SMBus, channel 3 flash access; all share one chip select and the data and clock pins | `find ESPI "Channel 3"`, `page ESPI 18` |
| G28 | LPC START field encodings | LPC 1.1 | LPC 1.1, section 4.2.1.1, page 15: 0000 start of a target cycle (memory, I/O, DMA), 0010 and 0011 grant for bus master 0 and 1, 1101 firmware memory read, 1110 firmware memory write, 1111 stop/abort; CYCTYPE + DIR encodings follow in 4.2.1.2 | `section LPC 4.2.1.1`, `table LPC --page 15` |
| G29 | PWM fan control signal frequency and tachometer output | PWM-FAN Rev 1.3 | 4-Wire PWM Controlled Fans 1.3, sections 2.1.3 and 2.1.4, page 9: PWM target 25 kHz, acceptable 21 to 28 kHz, VIL 0.8 V, pulled up to at most 5.25 V in the fan (3.3 V encouraged); tachometer two pulses per revolution, open collector or open drain, pulled up to 12 V on the motherboard | `find PWM-FAN "PWM Frequency"`, `page PWM-FAN 9` |

## NVM Express

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G30 | Admin command opcodes: Get Log Page, Identify, Set Features, Get Features, Firmware Commit, NVMe-MI Send and Receive | NVME-BASE 2.4 | NVMe Base 2.4, section 5, Figure 143, pages 202-203: Get Log Page 02h, Identify 06h, Abort 08h, Set Features 09h, Get Features 0Ah, Asynchronous Event Request 0Ch, Firmware Commit 10h, Firmware Image Download 11h, NVMe-MI Send 1Dh, NVMe-MI Receive 1Eh | `find NVME-BASE "Opcodes for Admin Commands"`, `table NVME-BASE --page 202` |
| G31 | NVMe-MI message header: MCTP message type, and the NMIMT values | NVME-MI 2.2 | NVMe-MI 2.2, section 3.1.1, Figure 20, pages 41-42: MCTP message type 4h; NMIMT 0h Control Primitive, 1h NVMe-MI Command, 2h NVMe Admin Command, 4h PCIe Command, 5h Asynchronous Event; ROR bit 7 (0 request, 1 response), CSI bit 0 selects Command Slot 0 or 1 | `find NVME-MI NMIMT --version 2.2`, `page NVME-MI 41 --to 42 --version 2.2` |
| G32 | PCI configuration header of an NVMe controller: where the memory register BARs and the class code sit | NVME-PCIE 1.4 | NVMe over PCIe 1.4, section 3.8.1, Figure 10, page 17: MLBAR (BAR0) 10h-13h, MUBAR (BAR1) 14h-17h, BAR2 18h index/data pair or vendor specific, CC class code 09h-0Bh (BCC, SCC, PI in Figure 15, page 18) | `find NVME-PCIE MLBAR`, `table NVME-PCIE --page 17` |

## OCP DC-SCM and DC-MHS

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G33 | LTPI frame types, their comma symbols and size | LTPI Rev 1.2 Ver 1.0 | LTPI Rev 1.2 Ver 1.0, section 3, Table 19, PDF page 52 (printed 46): K28.5 Link Detect and Link Speed Selection, K28.6 Capabilities Advertise and Configure/Accept, K28.7 LTPI Operational Frame; every frame is 16 symbols (160 bits in 8b/10b); base frequency 25 MHz SDR (3.1.1.1, page 53) | `find LTPI "Frame Types summary"`, `page LTPI 52 --to 53` |
| G34 | M-CRPS 73.5 mm form factor dimensions and the sideband signals on its card edge | M-CRPS 1.06 | M-CRPS 1.06 (the PDF says 1.06.00 RC1), section 2.6.1, Tables 2-2 and 2-3, pages 52-53: 40 x 73.5 x 185 mm; signal pins A19-A25 / B19-B25: PMBus SDA, PMBus SCL, PSON#, SMBAlert#, Return Sense / PS_KILL, +12V/+54V Remote sense, PWOK, A0 and A1 (SMBus address), +12VSB, Cold Redundancy Bus, 12V load share bus, Imon, VINOK. Same values as v1.00 RC4 (pages 34-35); 1.06 adds the 54 V output and the 265 mm length | `section M-CRPS 2.6`, `page M-CRPS 52 --to 53` |
| G35 | Signals on the M-PIC primary control panel connector | M-PIC R1 v1.11 | M-PIC 1.11, section 11.4.1, Table 23, pages 81-82: 12V_CP and GND, [SMB/I3C]_BMC_SDA/SCL from the DC-SCM BMC, PCP_SB[4:1] sideband GPIOs from the HPM FPGA (SB1 suggested for PRES_N or PESTI, SB2 for PWREN), optional USB 2.0 USB_PCP_DP/DN, SPI from the DC-SCM; 2x10 header pinout in Table 24 | `find M-PIC "Control Panel Pin"`, `page M-PIC 81 --to 82` |
| G36 | Signals of an M-XIO port | M-XIO R1 v1.04 RC1 | M-XIO 1.04, section 6, Table 2, pages 13-14: PER/PET PCIe lanes, REFCLK_D 100 MHz, SMSCL/SMSDA (SMBus up to 400 kHz or I3C after discovery, BMC domain), PERST_N, CBL_PRES_PESTI_N (cable presence and PESTI), 3p3AUX_MGMT, GND, FLEXIO_[0:6], USB2 | `section M-XIO 6`, `table M-XIO --page 13` |
| G37 | M-DNO HPM board types and their widths | M-DNO R1 v1.1 RC2 | M-DNO Rev 1.0 Version 1.1, section 9, pages 20-21: Type 2 and Type 3 are half width (210 mm), Type 4 is three-quarter width (295 mm); Type 1 (full width) is defined by M-FLW; DC-SCM and OCP NIC connector locations are common to all types relative to the datum | `section M-DNO 9`, `page M-DNO 20 --to 21` |
| G38 | M-FLW HPM power zones and their ratings | M-FLW R1 v1.2 RC3 | M-FLW Rev 1.0 Version 1.2 RC3, section 11, Table 5, page 60: Zone A M-CRPS connector ingress up to 3200 W, Zone B 2x6+12s PICPWR egress up to 864 W, Zone C near side riser PICPWR up to 252 W per connector, Zone D DC-SCM R2.x up to 50 W, Zone E OCP NIC R3.0 and Platform Custom Zone up to 160 W | `section M-FLW 11`, `page M-FLW 60` |
| G39 | PESTI protocol commands and their data byte values | M-PESTI R1 v1.2 RC2 | M-PESTI 1.2 RC2, section 3.4, page 13: Discovery Payload Request 00h, Virtual Wire Exchange 01h (a target without virtual wires answers 00h), Mux Switch Command 02h for fanout devices | `section M-PESTI 3.4`, `page M-PESTI 13` |
| G40 | M-SDNO HPM classes and their widths | M-SDNO v1.1 RC2 | M-SDNO R1.0 V1.1 RC2, section 8.1, pages 22-23: Class A 19" half width 210 mm, Class B 21" half width 250 mm, Class C 19" full width 426 mm, Class D 21" full width 512 mm, Class E 19" full width 426 mm with M-CRPS direct dock; length is variable up to Common Chassis Intervals | `section M-SDNO 8.1`, `page M-SDNO 22 --to 23` |

## SMBus, CMIS, SGPIO and PMBus

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G41 | SMBus Alert Response Address and Device Default Address | SMBUS 3.3.1 | SMBus 3.3.1, sections 6.2.2.6 and 6.2.2.7, page 35: Alert Response Address 0001 100b (see Appendix A, SMBALERT#); Device Default Address 1100 001b, reserved for the Address Resolution Protocol | `find SMBUS "Alert Response Address"`, `page SMBUS 35` |
| G42 | CMIS Module State Machine states and exit-condition priority | CMIS 5.4 | OIF-CMIS 5.4, section 6.3.2.2, Figure 6-3 and Table 6-10, page 87: Reset, Resetting, MgmtInit, ModuleLowPwr, ModulePwrUp, ModuleReady, ModulePwrDn, Fault; power-up starts in Reset and moves to MgmtInit when ResetS is false; exit priority ResetS, then FaultS, then all others | `section CMIS 6.3.2.2`, `page CMIS 87`, `render CMIS --page 87` (the diagram is a figure) |
| G43 | SGPIO bus signals and who drives them | SFF-8485 Rev 0.7 | SFF-8485 Rev 0.7, section 5, Table 2, PDF page 11 (printed 10): SClock, SLoad (last clock of a bit stream) and SDataOut driven by the initiator, SDataIn by the target and optional; all transmitters open drain | `section SFF-8485 5`, `table SFF-8485 --page 11` |
| G44 | PMBus Group Command Protocol rules | PMBUS-I 1.3.1 | 1.5 is gated (sent on request), so 1.3.1 is the newest open version. PMBus Part I 1.3.1, section 5.6.1, page 13: mandatory; commands for several devices in one transmission separated by REPEATED START, one command per device, executed when all see the STOP; not for commands that return data (STATUS_BYTE); with PEC each sub-packet has its own PEC | `section PMBUS-I 5.6.1`, `page PMBUS-I 13` |
| G45 | PMBus command codes for STATUS_BYTE, STATUS_WORD, READ_VIN, READ_VOUT, READ_IOUT, READ_TEMPERATURE_1, PMBUS_REVISION | PMBUS-II 1.3.1 | 1.5 is gated (sent on request), so 1.3.1 is the newest open version. PMBus Part II 1.3.1, Appendix command summary, page 116: STATUS_BYTE 78h, STATUS_WORD 79h, READ_VIN 88h, READ_VOUT 8Bh, READ_IOUT 8Ch, READ_TEMPERATURE_1 8Dh, READ_FAN_SPEED_1 90h, READ_POUT 96h, PMBUS_REVISION 98h; READ_VOUT itself in 18.4, page 98 | `find PMBUS-II READ_VOUT`, `table PMBUS-II --page 116` (one Logical Table over pages 112-120) |

## MCTP transport bindings and message types

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G46 | PCIe Vendor ID and VDM message code that identify MCTP over PCIe VDM | DSP0238 1.4.0 | DSP0238 1.4.0, section 6.2.1 packet field table, page 12: Vendor ID 0x1AB4 (6836, DMTF), Message Code 0111_1111b (Type 1 VDM), MCTP VDM Code 0000b | `find DSP0238 1AB4`, `page DSP0238 12` |
| G47 | How an I3C Controller sends an MCTP packet to an I3C Target, and what follows the message data | DSP0233 1.0.1 | DSP0233 1.0.1, section 5.2.1, Figure 4 and Table 1, pages 15-16: a private write to the Target's dynamically assigned address carries the MCTP header and data, followed by a PEC byte (clause 5.3.1) | `section DSP0233 5.2`, `page DSP0233 16`, `render DSP0233 --page 16` |
| G48 | How an MCTP packet is framed on a serial link | DSP0253 1.0.0 | DSP0253 1.0.0, section 7, page 10: 0x7E flag first and last; 0x7E in the data becomes 0x7D 0x5E and 0x7D becomes 0x7D 0x5D; CRC-16 CCITT frame check; packet size is byte count + 4 | `find DSP0253 0x7E`, `page DSP0253 10` |
| G49 | Transport-specific MCTP control commands of the KCS binding | DSP0254 1.0.0 | DSP0254 1.0.0, section 7, Table 6, page 14: Register Endpoint 0xF0, Get MCTP Packet 0xF1, Enable MCTP SMS_ATN 0xF2 | `find DSP0254 "Register Endpoint"`, `table DSP0254 --page 14` |
| G50 | How a host finds an MCTP Host Interface in the SMBIOS tables | DSP0256 2.0.0 | DSP0256 2.0.0, section 9.1, Table 2, page 18: a Type 42 structure whose Interface Type is in the MCTP Host Interfaces range of DSP0239, with a Protocol Record of type MCTP (03h) carrying MCTP protocol version (WORD, 0x0103 for 1.3.1), link-layer type, instance number and characteristics | `find DSP0256 "Type 42"`, `page DSP0256 18`, `table DSP0256 --page 18` |
| G51 | USB interface descriptor values that identify an MCTP over USB interface | DSP0283 1.1.1 | DSP0283 1.1.1, section 6.2.1.1, Table 1, page 13: class 0x14, sub-class 0x0 (MC and managed device, no packet spanning; 0x1 host interface), protocol 0x1 (MCTP 1.x), two bulk endpoints; sub-class 0x2 with packet spanning in 6.2.2.1, page 15 | `find DSP0283 "Class code"`, `page DSP0283 13` |
| G52 | How an MCTP packet sits in an MMBI packet | DSP0284 1.0.1 | DSP0284 1.0.1, section 5.2, Table 1, page 10: MMBI packet type 0100b, header version 0001b, Null destination and source EIDs, padding to a 4-byte multiple | `find DSP0284 "Packet Type"`, `section DSP0284 5.2`, `page DSP0284 10` (Figure 1's rotated labels extract as single letters) |
| G53 | Layout of an MCTP message in an Extended PCC subspace | DSP0292 1.0.0 | DSP0292 1.0.0, sections 8.4 and 8.4.1, Figure 2, page 14: 16-byte header (PCC Signature, Flags, Length, Command = "MCTP", little-endian 0x5054434D), MCTP transport header at offset 16, message body from offset 20 | `find DSP0292 Signature`, `page DSP0292 14` |
| G54 | Which transport bindings NVMe Management Messages over MCTP are defined for, and where the message type number lives | DSP0235 1.0.1 | DSP0235 1.0.1, sections 7.1 and 7.2, page 9: DSP0237 (SMBus) and DSP0238 (PCIe); the number itself is assigned in DSP0239 (0x04, see G9) | `find DSP0235 "transport bindings"`, `page DSP0235 9` |
| G55 | MCTP message type of CXL FM API messages and their IC and TO bits | DSP0234 1.0.0 | DSP0234 1.0.0, section 7.4.1, Table 1, page 11: 0x07; IC 0b; TO 1b on requests and event notifications, 0b on responses | `find DSP0234 0x07`, `page DSP0234 11` |
| G56 | MCTP message type of CXL Type 3 CCI messages and the version reported | DSP0281 1.0.0 | DSP0281 1.0.0, sections 7.1 and 7.2, page 11: 0x08; version 1.0 reported as 0xF1F0FF00 | `find DSP0281 0x08`, `page DSP0281 11` |
| G57 | MCTP message type of PCIe-MI messages | DSP0291 1.0.0 | DSP0291 1.0.0, sections 9.1 and 9.2, page 13: 0x09; version 1.0 reported as 0xF1F0FF00 | `find DSP0291 "message type number"`, `page DSP0291 13` |

## PLDM companion specifications

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G58 | MCTP message type and IC bit of a PLDM message | DSP0241 1.0.0 | DSP0241 1.0.0, section 6.1, Table 1, page 8: PLDM = 0x01 (000_0001b), IC 0b | `find DSP0241 "Message Type"`, `page DSP0241 8` |
| G59 | PLDM File Transfer command codes and what DfOpen returns | DSP0242 1.0.1 | DSP0242 1.0.1, section 9, Table 6, page 27: DfOpen 0x01, DfClose 0x02, DfHeartbeat 0x03, DfProperties 0x10, DfGetFileAttribute 0x11, DfSetFileAttribute 0x12, DfRead 0x20 (MultipartReceive), DfFIFOSend 0x21 (MultipartSend); DfOpen returns the FileDescriptor used by DfRead, DfHeartbeat and DfClose (9.2, page 29) | `find DSP0242 "Command Codes"`, `table DSP0242 --page 27` |
| G60 | PLDM for SMBIOS Data Transfer command codes | DSP0246 1.0.1 | DSP0246 1.0.1, section 8.2, Table 3, page 11: GetSMBIOSStructureTableMetadata 0x01, SetSMBIOSStructureTableMetadata 0x02, GetSMBIOSStructureTable 0x03, SetSMBIOSStructureTable 0x04, GetSMBIOSStructureByType 0x05, GetSMBIOSStructureByHandle 0x06 | `find DSP0246 GetSMBIOSStructureTable`, `table DSP0246 --page 11` |
| G61 | PLDM for BIOS Control and Configuration command codes | DSP0247 1.0.0 | DSP0247 1.0.0, section 8, Table 31, page 35: GetBIOSTable 0x01, SetBIOSTable 0x02, UpdateBIOSTable 0x03, GetBIOSTableTags 0x04, SetBIOSTableTags 0x05, AcceptBIOSAttributesPendingValues 0x06, SetBIOSAttributeCurrentValue 0x07, GetBIOSAttributeCurrentValueByHandle 0x08, GetBIOSAttributePendingValueByHandle 0x09, GetBIOSAttributeCurrentValueByType 0x0a, GetBIOSAttributePendingValueByType 0x0b, GetDateTime 0x0c | `find DSP0247 GetBIOSTable`, `page DSP0247 35` |
| G62 | State set ID and values of Health State | DSP0249 1.4.0 | DSP0249 1.4.0, section 6.3, Table 1, page 12: set 1; 1 Normal/OK, 2 Non-Critical/Warning, 3 Critical, 4 Fatal, 5 Upper Non-Critical, 6 Lower Non-Critical, 7 Upper Critical, 8 Lower Critical, 9 Upper Fatal, 10 Lower Fatal | `find DSP0249 "Health State"`, `page DSP0249 12` |
| G63 | PLDM for FRU Data command codes | DSP0257 2.0.0 | DSP0257 2.0.0, section 13, Table 7, page 23: GetFRURecordTableMetadata 0x01, GetFRURecordTable 0x02, SetFRURecordTable 0x03, GetFRURecordByOption 0x04, ReadFRUDataItem 0x10, WriteFRUDataItem 0x11, FindFRUFiles 0x18, GetFRUFileMetadata 0x19 | `find DSP0257 "Command Codes"`, `page DSP0257 23`, `table DSP0257 --page 23` |
| G64 | RDE command codes | DSP0218 1.2.0 | DSP0218 1.2.0, section 10, Table 51, pages 111-113: NegotiateRedfishParameters 0x01, NegotiateMediumParameters 0x02, GetSchemaDictionary 0x03, GetSchemaURI 0x04, GetResourceETag 0x05, GetOEMCount 0x06 to GetSchemaFile 0x0C, RDEOperationInit 0x10, SupplyCustomRequestParameters 0x11, RetrieveCustomResponseParameters 0x12, RDEOperationComplete 0x13, RDEOperationStatus 0x14, RDEOperationKill 0x15, RDEOperationEnumerate 0x16, RDEMultipartSend 0x30, RDEMultipartReceive 0x31 | `find DSP0218 NegotiateMediumParameters`, `table DSP0218 --page 111` (one Logical Table over pages 111-113) |

## SPDM companion specifications

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G65 | MCTP message type of SPDM and the version it reports | DSP0275 1.0.2 | DSP0275 1.0.2, sections 4.5.1 and 4.7, page 9: SPDM = 0x05 (000_0101b), IC 0b; version 1.0.2 reported as 0xF1F0F200 | `find DSP0275 "message type"`, `page DSP0275 9`, `table DSP0275 --page 9` |
| G66 | MCTP message type of Secured Messages and the size of the Partial Sequence Number | DSP0276 2.0.0 | DSP0276 2.0.0, section 4, Figure 1, page 8: message type 6, IC 0; Partial Sequence Number is 2 bytes, the low 16 bits of the DSP0277 sequence number; in 2.0.0 the header also carries Attributes, LTD ID, LTD Segment Number and Protected Payload Offset | `find DSP0276 "message type 6"`, `page DSP0276 8` |
| G67 | Fields of a Secured Message | DSP0277 2.0.0 | DSP0277 2.0.0, section 7.1, Figure 1 and Table 1, pages 14-17: Session ID (4 bytes), Attributes (2, new in 2.0.0), Sequence Number (S bytes, set by the transport binding), Length (4), LTD ID (2), LTD Segment Number (4), Protected Payload Offset (2), LTD Segment Length (4), LTD Segment, Random Data, MAC; 1.3.0 had Application Data Length and Application Data where 2.0.0 has the Layered Transport Data fields | `find DSP0277 "Session ID"`, `page DSP0277 14 --to 17`, `table DSP0277 --page 15` (Table 1, pages 15-18) |
| G68 | SCSI SECURITY PROTOCOL value for SPDM and how the SPDM operation is passed | DSP0286 1.0.0 | DSP0286 1.0.0, sections 7.2.2.1 and 7.2.2.2, Tables 17 and 18, pages 33-34: SECURITY PROTOCOL 0xE8; SECURITY PROTOCOL SPECIFIC bits [1:0] ConnectionID, bits [7:2] SPDMOperation | `find DSP0286 0xE8`, `page DSP0286 33 --to 34` |
| G69 | TCP port assigned to SPDM | DSP0287 1.0.0 | DSP0287 1.0.0, section 5, page 9: IANA port 4194; one SPDM communication does not span TCP connections | `find DSP0287 4194` |
| G70 | Generic Authorization message header and how request and response codes are told apart | DSP0289 1.0.0 | DSP0289 1.0.0, section 9.1.6, Table 15, page 50: byte 0 RequestResponseCode (0x00 to 0x7F responses, 0x80 to 0xFF requests), byte 1 reserved, payload from byte 2; an unsupported request gets AUTH_ERROR with ErrorCode UnsupportedRequest | `section DSP0289 9.1.6`, `page DSP0289 50`, `table DSP0289 --page 50` |

## NC-SI

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G71 | EtherType of NC-SI Control Packets and the Get Link Status command and response codes | DSP0222 1.2.1 | DSP0222 1.2.1, section 8.1.1, Table 9, page 69: EtherType 0x88F8, destination address broadcast; sections 8.4.23 and 8.4.24, page 98: command 0x0A, response 0x8A | `find DSP0222 0x88F8`, `section DSP0222 8.4.23`, `page DSP0222 98` |
| G72 | MCTP message types used by NC-SI over MCTP | DSP0261 1.3.1 | DSP0261 1.3.1, section 5.3, Table 1, page 12: NC-SI Control 0x02, Ethernet (Pass-through) 0x03 | `find DSP0261 "Message types"`, `table DSP0261 --page 12` |
| G73 | How NC-SI is exposed over USB | DSP0296 1.0.0 | DSP0296 1.0.0, sections 8.1 and 8.2, page 11: the NCs are USB functions on a bus whose host controller is the MC, exposed as a CDC ECM or NCM subclass; up to eight packages with 31 channels each; an NC may share a composite device with an MCTP over USB (DSP0283) function | `section DSP0296 8.2`, `page DSP0296 11` |

## SMBIOS

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G74 | Which structures a compliant SMBIOS implementation must provide | DSP0134 3.10.0 | DSP0134 3.10.0, section 6.2, Table 4, pages 28-29: Firmware Information (Type 0), System Information (1), System Enclosure (3), Processor Information (4), Cache Information (7), System Slots (9), Physical Memory Array (16), Memory Device (17), Memory Array Mapped Address (19), System Boot Information (32) | `section DSP0134 6.2`, `table DSP0134 --page 28` (one Logical Table over pages 28-29) |

## Redfish documents

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G75 | Properties every Redfish resource carries, and which are required | DSP0268 2026.2 | DSP0268 2026.2, section 3.1.1, page 13: @odata.context, @odata.etag, @odata.id (required), @odata.type (required), Description, Id (required), Name (required), Oem | `section DSP0268 3.1`, `page DSP0268 13`, `table DSP0268 --page 13` |
| G76 | Values of the Sensor resource's ReadingType | DSP2046 2026.2 | DSP2046 2026.2, section 6.126.5.7, pages 1004-1006: AbsoluteHumidity, AirFlow (deprecated v1.7), AirFlowCMM, Altitude, Barometric, ChargeAh, Current, EnergyJoules and the rest of the list through Voltage; the property itself in 6.126.3, page 997 | `section DSP2046 6.126.5.7`, `page DSP2046 1004 --to 1006`, `table DSP2046 --page 1004` (the ReadingType values table is the third one on page 1004 and runs over pages 1004-1006) |
| G77 | How the Redfish host interface is described in SMBIOS and which device types it allows | DSP0270 1.3.1 | DSP0270 1.3.1, sections 7.2 and 7.3.1, pages 15-16: Type 42 with interface type 40h (network host interface); device type 02h USB, 03h PCI/PCIe, 04h USB v2, 05h PCI/PCIe v2, 80h-FFh OEM | `find DSP0270 "Type 42"`, `section DSP0270 7.3.1`, `page DSP0270 15 --to 16`, `table DSP0270 --page 15` |
| G78 | ReadRequirement values in an interoperability profile and the default | DSP0272 1.10.0 | DSP0272 1.10.0, section 8.4.3.3, page 28: Mandatory (default), Supported, Recommended, IfImplemented, IfPopulated, Conditional | `section DSP0272 8.4.3.3`, `page DSP0272 28`, `table DSP0272 --page 28` |
| G79 | Which schemas define a PowerState property | DSP2053 2026.2 | DSP2053 2026.2, section 3 reference guide, pages 220-221: Chassis, Manager, Processor, Switch, ComputerSystem, Circuit, OutletGroup, Outlet (also as an action parameter of BreakerControl and PowerControl; PowerDistribution's PowerControl parameter is new in 2026.2) | `find DSP2053 PowerState`, `page DSP2053 220 --to 221`, `table DSP2053 --page 220`, `table DSP2053 --page 221` (the guide is one table over pages 8-330; only the rows starting on the asked page are printed, after a `note:` line) |
| G80 | Severity, message text and resolution of Base.PropertyValueNotInList | DSP2065 2026.2 | DSP2065 2026.2, section 2.3.81, pages 66-67: Warning; "The value '<1>' for the property '<2>' is not in the list of acceptable values."; resolution: choose a value from the enumeration list and resubmit; version added v1.0 | `find DSP2065 PropertyValueNotInList`, `page DSP2065 66 --to 67` |

## OCP Security and OCP NIC

Rows G81 onwards were added in M10, one per document of the second round
of publishers (OCP Security and NIC, SNIA SFF, NIST, Arm, TCG, UEFI
Forum). TCG and UEFI Forum documents come from the Internet Archive; the
version is the one on the cover of the archived file.

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G81 | Which signature algorithms Caliptra accepts for firmware images | CALIPTRA 2.0 | CALIPTRA 2.0, section 4.5.13, pages 67-68: ECDSA over a SHA-384 image hash, optionally LMS (LMS_SHA256_M24_H15 with LMOTS_SHA256_N24_W4, 32 vendor trees and 1 owner tree) for CNSA 2.0, and from 2.0 optionally ML-DSA-87 (FIPS 204) alongside ECDSA | `find CALIPTRA "ML-DSA"`, `page CALIPTRA 67 --to 68` |
| G82 | What an attester device must support of SPDM | OCP-ATTEST 1.0 | OCP-ATTEST 1.0, sections 8.5.1 and 8.5.2, page 25: certificate digests and certificates on request, signed challenge responses (optional in SPDM, required here), the capabilities of the "Required Capabilities for SPDM" table, SPDM 1.0 or higher (items 2, 10-13) | `find OCP-ATTEST SPDM`, `page OCP-ATTEST 25` (the PDF has no bookmarks, so `section` has nothing to search) |
| G83 | SMBus address of the FRU EEPROM on an OCP NIC 3.0 card | OCP-NIC 1.6.0 | OCP-NIC 1.6.0, section 5.9.1, Table 64, page 197, lines 3883-3899: 8-bit addresses 0xA0/0xA1 (slot 0), 0xA4/0xA5 (slot 1), 0xA8/0xA9 (slot 2), 0xAC/0xAD (slot 3); A2 and A1 follow SLOT_ID[1:0] on pins OCP_A6 and OCP_B7, A0 is fixed 0 | `find OCP-NIC "FRU EEPROM"`, `table OCP-NIC --page 197` |

## SFF module management

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G84 | Meaning of the Diagnostic Monitoring Type bits (A0h byte 92) | SFF-8472 Rev 12.5a | SFF-8472 Rev 12.5a, sections 8.8 and 8.9, pages 32-33: bit 6 digital diagnostics implemented (then temperature, supply voltage, bias, transmit and receive power monitors and the A2h thresholds at bytes 0-55 are all mandatory), bit 5 internally calibrated, bit 4 externally calibrated (A/D counts, calibration constants at A2h bytes 56-95), bit 3 received power is average (set) or OMA (clear), bit 2 an address change sequence is needed before A2h | `find SFF-8472 "Byte 92"`, `page SFF-8472 32 --to 33` |
| G85 | Where the module temperature and supply voltage monitors are | SFF-8636 Rev 2.12 | SFF-8636 Rev 2.12, section 6.2.4 Free Side Device Monitors, page 36: Page 00h bytes 22-23 temperature MSB/LSB, bytes 26-27 supply voltage MSB/LSB | `find SFF-8636 "Temperature MSB"`, `page SFF-8636 36` |
| G86 | Identifier values of SFP, QSFP, QSFP+, QSFP28, QSFP-DD, OSFP and CMIS modules | SFF-8024 Rev 4.14 | SFF-8024 Rev 4.14, section 4.2 Transceiver References, pages 16-17: 03h SFP/SFP+/SFP28 (SFF-8472), 0Ch QSFP, 0Dh QSFP+ (SFF-8636 or SFF-8436), 11h QSFP28 (SFF-8636), 18h QSFP-DD, 19h OSFP, 1Eh QSFP+ or later with CMIS | `find SFF-8024 "QSFP-DD"`, `page SFF-8024 16 --to 17` |

## NIST and Arm

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G87 | The three roots of trust of SP 800-193 and what each is responsible for | SP800-193 2018 | SP800-193 2018, sections 4.1 to 4.1.4, pages 27-29: the Root of Trust for Update (RTU) authenticates firmware updates, the Root of Trust for Detection (RTD) detects corruption of firmware and critical data, the Root of Trust for Recovery (RTRec) recovers them; each may anchor a Chain of Trust (CTU, CTD, CTRec). The rotated "available free of charge" margin text of this PDF extracts as stray characters at the start of lines | `section SP800-193 4.1`, `page SP800-193 27 --to 28` |
| G88 | Which in-band host interfaces SBMR lists between the host SoC and the BMC | SBMR 3.0 | SBMR 3.0, section 1.3.1, page 19: IPMI SSIF Host Interface, Redfish Host Interface, MCTP Host Interface over an in-band medium such as MMBI; Table 2 maps the use cases (SMBIOS table, boot progress, event log, BIOS settings) to the three | `find SBMR SSIF`, `page SBMR 19` |
| G89 | What SBSA requires of the watchdog | SBSA 8.0 | SBSA 8.0, section 1.2.7, page 23: RS_L3WD_01, a base server system must implement a Non-secure Generic Watchdog; RS_L6WD_01, its architecture version must be v1 (W_IIDR[19:16] == 0001b), because v0 at 1 GHz limits the refresh period to about 4 seconds | `find SBSA "Generic Watchdog"`, `page SBSA 23` |
| G90 | The BBR recipes and which operating systems require SBBR | BBR 2.2 | BBR 2.2, sections 3 to 3.2, pages 8-10: SBBR, EBBR and LBBR; SBBR is sections 4 to 8 (UEFI, ACPI, SMBIOS and the rest) and is required by Windows Server, Windows 11, Windows IoT Enterprise, VMware ESXi, Amazon Linux and Oracle Linux; EBBR is the reduced UEFI environment, typically U-Boot | `find BBR SBBR`, `page BBR 10` |

## TCG

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G91 | Which algorithms the TPM 2.0 Library marks deprecated | TPM2-P0 185 | TPM2-P0 185, section 3.1.1, page 23: TPM_ALG_TDES and TPM_ALG_SHA1, deprecated in version 184 (SHA1 is withdrawn by NIST on 1 January 2031); the four parts are searched together, so `find` lists the other parts' hits as well | `find TPM2-P0 SHA1`, `page TPM2-P0 23` |
| G92 | Which hierarchy holds sequence objects and sessions, and whether its objects can be persistent | TPM2-P1 185 | TPM2-P1 185, sections 11.4.5 (page 84), 27.2.4 (page 216) and 34.3 (page 254): the NULL hierarchy; its objects cannot be made persistent | `find TPM2-P1 "Null Hierarchy"`, `page TPM2-P1 84` |
| G93 | TPM_ALG_ID values of RSA, ECC, SHA1, SHA256, SHA384 and SHA512, and the command codes of TPM2_Startup and TPM2_PCR_Extend | TPM2-P2 185 | TPM2-P2 185, section 6.3, page 42: 0x0001, 0x0023, 0x0004 (deprecated, see Part 0), 0x000B, 0x000C, 0x000D; section 6.5.2, pages 49 and 51: TPM_CC_Startup 0x00000144, TPM_CC_PCR_Extend 0x00000182 | `find TPM2-P2 TPM_ALG_SHA256`, `page TPM2-P2 42`, `find TPM2-P2 "TPM_CC_Startup "` |
| G94 | Layout of the TPM2_PCR_Extend command | TPM2-P3 185 | TPM2-P3 185, section 22.2.2, Tables 130 and 131, page 194: tag TPM_ST_SESSIONS, commandCode TPM_CC_PCR_Extend {NV}, handle @pcrHandle of type TPMI_DH_PCR+ (Auth Index 1, Auth Role USER), parameter digests of type TPML_DIGEST_VALUES; the response carries tag, responseSize and responseCode only | `find TPM2-P3 TPM_CC_PCR_Extend`, `page TPM2-P3 194` |
| G95 | Event type values of EV_SEPARATOR, EV_S_CRTM_CONTENTS and EV_S_CRTM_VERSION, and which PCRs they go to | TCG-PFP 1.06 Revision 52 | TCG-PFP 1.06 Revision 52, section 10.4.1 Event Types, pages 126-130 (the table spans the pages): 0x00000004 EV_SEPARATOR for PCRs 0 to 7, 0x00000007 EV_S_CRTM_CONTENTS and 0x00000008 EV_S_CRTM_VERSION for PCR[0] only; 0x00000001 EV_POST_CODE is deprecated as of PFP 1.06 | `find TCG-PFP EV_S_CRTM_VERSION`, `page TCG-PFP 128 --to 130` |
| G96 | How the Compound Device Identifier is derived | DICE-HW 1.0 Revision 0.91 | DICE-HW 1.0 Revision 0.91, section 4, page 8: by a one-way function from the Unique Device Secret and the TCB Component Identifier (the measurement of the First Mutable Code); the DICE alone reads the UDS after reset and before handing control to the FMC, so a change to the UDS or to any measured component changes the CDI (Figure 1 is a figure). The PDF has no bookmarks; the outline comes from the contents page | `find DICE-HW "Unique Device Secret"`, `page DICE-HW 8` |
| G97 | Fields of the DiceTcbInfo certificate extension | DICE-ATT 1.2 | DICE-ATT 1.2, section 6.1.1, pages 26-27: vendor [0], model [1], version [2], svn [3], layer [4], index [5], fwids [6], flags [7], vendorInfo [8], type [9], all OPTIONAL; an AuthorityKeyIdentifier extension MUST accompany it | `find DICE-ATT DiceTcbInfo`, `page DICE-ATT 26 --to 27` |

## UEFI Forum

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G98 | Numeric values of EFI_SUCCESS, EFI_LOAD_ERROR, EFI_INVALID_PARAMETER, EFI_UNSUPPORTED, EFI_NOT_FOUND and EFI_ACCESS_DENIED | UEFI 2.11 | UEFI 2.11, Appendix D Status Codes, pages 2068-2069: 0, 1, 2, 3, 14, 15 (error codes carry the high bit of EFI_STATUS set) | `find UEFI EFI_LOAD_ERROR`, `page UEFI 2068 --to 2069` |
| G99 | The PCC subspace structure types | ACPI 6.6 | ACPI 6.6, sections 14.1.2 and 14.1.3, pages 870-871: type 0 Generic Communications Subspace, types 1 and 2 HW-Reduced Communications Subspaces, types 3 and 4 extended PCC subspaces, type 5 Hardware Register-Based PCC Subspace | `find ACPI "Generic Communications Subspace"`, `page ACPI 870` |
| G100 | HOB type values | PI 1.10 | PI 1.10, section III-5.3 PHIT HOB, page 482: EFI_HOB_TYPE_HANDOFF 0x0001, MEMORY_ALLOCATION 0x0002, RESOURCE_DESCRIPTOR 0x0003, GUID_EXTENSION 0x0004, FV 0x0005, CPU 0x0006, MEMORY_POOL 0x0007, FV2 0x0009, LOAD_PEIM_UNUSED 0x000A, UEFI_CAPSULE 0x000B, FV3 0x000C, RESOURCE_DESCRIPTOR2 0x000D, UNUSED 0xFFFE, END_OF_HOB_LIST 0xFFFF | `find PI EFI_HOB_TYPE_HANDOFF`, `page PI 482` |

## Redfish bundles

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G101 | Severity, text, arguments and resolution of Base.PropertyValueTypeError, as the registry states them | DSP8011 2026.2 | DSP8011 2026.2, Base 1.24.0, `#/Messages/PropertyValueTypeError`: MessageId `Base.1.24.PropertyValueTypeError`, severity Warning, two arguments; the text, verbatim: "The value '%1' for the property '%2' is not a type that the property can accept."; %1 is the value provided, %2 the property name; resolution: correct the value for the property in the request body and resubmit the request if the operation failed | `extract DSP8011`, `registry DSP8011 Base PropertyValueTypeError` |
| G102 | What a property entry of an interoperability profile may specify | DSP8013 2026.1 | DSP8013 2026.1, RedfishInteroperabilityProfile v1.10.0, `#/definitions/PropertyProfile`: ReadRequirement and WriteRequirement (enums), ReplacedByProperty, ReplacesProperty, Priority, Purpose, MinCount, MinSupportValues, Comparison, Values, ConditionalRequirements and nested PropertyRequirements; ReadRequirement takes Mandatory, Supported, Recommended, IfImplemented, IfPopulated, Conditional, Excluded (Product profiles only) or None, Mandatory being the default when absent (`#/definitions/ReadRequirement`) | `extract DSP8013`, `schema DSP8013 RedfishInteroperabilityProfile --definition PropertyProfile`, `schema DSP8013 RedfishInteroperabilityProfile --definition ReadRequirement` |

## PLDM Platform Descriptor Records

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G103 | Fields of the common PDR header and the PDR type number of the Numeric Sensor PDR | DSP0251 1.0.0 | DSP0251 1.0.0, section 11.1, Table 3, page 28: RecordHandle (uint32), PDRHeaderVersion (uint8, 0x01 for the PDRs this specification defines), PDRType (uint8), RecordChangeNumber (uint16), DataLength (uint16, the PDR data bytes after it); section 11.2, Table 4, pages 29-30: Numeric Sensor PDR is type 2 | `find DSP0251 "Common PDR header"`, `table DSP0251 --page 28`, `table DSP0251 --page 29` (joins pages 29-30) |

## Catalog additions of 2026-10-21

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G104 | MMBI Capability Descriptor: signature, version, channel count, buffer pointers and the buffer type of the VPSCB buffers | DSP0282 1.1.0 | DSP0282 1.1.0, section 7.1, Table 1, pages 15-17: bytes 0:5 the ASCII signature "#MMBI$" (absent means no MMBI); byte 6 bits [3:0] the MMBI version (0001b 1.0, legacy; 0010b 1.1); byte 7 bits [6:4] NOI, the number of channels (000b channel 0 only, 64-byte header; up to 110b, seven channels); bytes 8:11 B2H_BA and 12:15 H2B_BA, buffer base addresses in 8-byte units from the start of the descriptor; byte 24 bits [3:0] BUFT, 0001b = Variable Packet Size Circular Buffers v1 (section 7.2) | `find DSP0282 "MMBI Signature"`, `table DSP0282 --page 15` (joins pages 15-17; rows 6 and 24 print without their byte number, see the limit), `page DSP0282 15 --to 17` |
| G105 | Registry or standards body IDs and the layout of the standards body or vendor-defined header (SVH) | DSP0293 1.0.0 | DSP0293 1.0.0, section 7.1, Table 1, pages 12-14: 0x0 DMTF (vendor ID length 0), 0x1 TCG (2), 0x2 USB (2), 0x3 PCI-SIG (2), 0x4 IANA (4, the Private Enterprise Number), 0x5 HDBaseT (4), 0x6 MIPI (2), 0x7 CXL (2), 0x8 JEDEC (2), 0x9 VESA (0), 0xA IANA CBOR (variable), 0xB DMTF-DSP (2); section 8.1, Table 2, page 15: byte 0 ID (1 byte, a Table 1 value), byte 1 VendorIDLen (1 byte, 0 when the registry itself defines the payload), byte 2 VendorID (VendorIDLen bytes, absent when 0) | `find DSP0293 "Registry or standards body ID"`, `table DSP0293 --page 12` (joins pages 12-14), `table DSP0293 --page 15` |
| G106 | Where the CXL Get Health Info fields appear in Redfish | DSP0288 1.4.0 | DSP0288 1.4.0, section 3, Table 1, pages 8-10 (rows on page 9): Health Status to `Status` on many resources (Comment 3); Life Used to MemoryMetrics `CapacityUtilizationPercent`; Corrected Volatile and Corrected Persistent Error Count to MemoryMetrics `CorrectedVolatileErrorCount` and `CorrectedPersistentErrorCount`; Additional Status [4] and [5] to Memory `Status/Conditions` (Comment 4); Dirty Shutdown Count to MemoryMetrics `DirtyShutdownCount` | `find DSP0288 "Life Used"`, `table DSP0288 --page 8` (joins pages 8-10) |
| G107 | The SPDM certificate chain models and where each may be used | DSP2058 1.3.0 | DSP2058 1.3.0, section 8.2.1 page 25 and section 8.2.1.1, Table 3, pages 25-26: DeviceCert (SPDM 1.0, one device certificate for hardware identity), AliasCert (SPDM 1.2, a device certificate that signs alias certificates for firmware identity, made for TCG DICE chains; the Responder sets ALIAS_CERT_CAP=1 in CAPABILITIES, the Requester has no such flag), GenericCert (SPDM 1.3, chains that fit neither); slot 0 must hold DeviceCert or AliasCert, GenericCert only slots 1-7; models mix only with MULTI_KEY_CAP=1 | `find DSP2058 "Certificate chain models"`, `page DSP2058 25`, `table DSP2058 --page 25` (joins pages 25-26) |
| G108 | Identify Namespace (CNS 00h): where NSZE, NCAP, NUSE, NLBAF, FLBAS and the first LBA Format sit, and the fields of an LBA Format entry | NVME-NVM 1.3 | NVME-NVM 1.3, section 4.1.5.1, Figure 123, pages 85-93: NSZE bytes 07:00, NCAP 15:08, NUSE 23:16, NLBAF byte 25 (0's based), FLBAS byte 26, LBAF0 bytes 131:128 (LBAF1 135:132); Figure 125, page 94: RP bits 25:24 (00b best to 11b degraded), LBADS bits 23:16 (a power of two; non-zero values below 9 are not supported, 0h means not available), MS bits 15:00 (metadata bytes per LBA) | `find NVME-NVM NSZE`, `table NVME-NVM --page 85`, `page NVME-NVM 93`, `table NVME-NVM --page 94` |

## Catalog additions of 2026-11-08

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G109 | RedPath: what a step predicate can be, the relational and logical operators with their precedence, and how a `.` in a property name is written | DSP0285 1.1.0 | DSP0285 1.1.0, section 3.1, pages 10-11: a RedPath is an absolute path from `/redfish/v1`, a sequence of steps `NodeName` or `NodeName[Predicate]`; Predicate is an Index, `*`, `last()`, a BooleanExpr or `NodeName.NodeName`; RelationalOp `=`, `<`, `<=`, `>`, `>=`, `!=`; LogicalOp `and`, `or`; precedence from highest `()`, then `<=` `<` `>=` `>`, then `=` `!=`, then `and`, then `or`, all left associative; a `.` in a property name is escaped with `\` (`[@odata\.id]`); section 3, Table 1, pages 8-9: array indexes are 0-based | `find DSP0285 "RelationalOp"`, `page DSP0285 10 --to 11`, `table DSP0285 --page 8` (joins pages 8-9) |
| G110 | DMTF device policy: how SPDM Authorization identifies it, its layout, and the privilege bits of the SPDM and PLDM policy bytes | DSP0294 1.0.0 | DSP0294 1.0.0, section 10.1, page 15: SVH ID 0xB (DMTF-DSP), VendorID 294; section 10.2, Table 2, pages 15-16: byte 0 DSP274Len (0 or 1), byte 1 DSP274Policy (Len0 bytes), byte 1 + Len0 PLDMlen (0 or 1), byte 2 + Len0 PLDMpolicy (Len1 bytes), a length of 0 on modify keeps the current setting; Table 3, page 16: bit 0 GetKeyPairInfoPrivilege, bit 1 SetKeyPairInfoPrivilege, bit 2 CertificateAndSlotPrivilege (SLOT_MANAGEMENT, GET_CSR, SET_CERTIFICATE), bits [7:3] reserved; Table 4, page 17: bit 0 FirmwareUpdatePrivilege (RequestUpdate, ActivateFirmware, RequestDownstreamDeviceUpdate from a UA), bit 1 UpdateSecurityRevisionPrivilege, bits [7:2] reserved | `find DSP0294 "DSP274Policy"`, `page DSP0294 15`, `table DSP0294 --page 15` (joins pages 15-16), `table DSP0294 --page 16 --index 2`, `table DSP0294 --page 17` |

## Catalog additions of 2026-11-09

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G111 | The DMTF OEM record inside IPMI FRU data: record type, the format byte, the manufacturer ID and where the DMTF FRU data starts | DSP0220 1.0.1 | DSP0220 1.0.1, section 8.3.2, Table 5, page 19: Record Type ID 1 byte 0xC0 (the IPMI FRU specification reserves 0xC0-0xFF for OEM records); the next byte 0x82 ([7] End of Field set, the DMTF record is the last record; [6:4] reserved; [3:0] Record Format Version 0x02); Record Length, Record Checksum and Header Checksum 1 byte each; Manufacturer ID 3 bytes 0xB41A00 (DMTF identifier 0x1AB4, the DMTF Vendor ID registered in PCI-SIG, least significant byte first); DMTF FRU Header Offset 4 bytes, the offset to the start of the DMTF FRU Files Record Header; section 8.3.1, pages 17-18: the record bridges legacy IPMI FRU data to the DMTF FRU Record | `find DSP0220 "DMTF OEM IPMI Record"`, `table DSP0220 --page 19` |
| G112 | Which Platform Message Registry MessageIDs an IPMI intrusion sensor PET maps to | DSP0244 1.2.0 | DSP0244 1.2.0, section 5.1, Table 1, pages 9-10: sensor type 05h, reading type 6Fh; offset 00h Chassis Intrusion assert PLAT0004 (Chassis Open), deassert PLAT0005 (Chassis Closed); 01h Drive Bay PLAT0006/PLAT0007; 02h I/O Card Area PLAT0008/PLAT0009; 03h Processor Area PLAT0010/PLAT0011; 04h LAN Disconnect PLAT0012 (Disconnected)/PLAT0013 (Connected); 05h Unauthorized Dock assert PLAT0017, deassert PLAT0016; 06h FAN Area PLAT0018/PLAT0019; section 5, page 9: the MessageIDs are DSP8007's, N/A where it defines none | `find DSP0244 "Intrusion Sensor"`, `page DSP0244 9`, `table DSP0244 --page 9` (joins pages 9-10) |
| G113 | PMCI Test Tools Interface: the Protocol Type values and the first message response codes | DSP0280 1.1.0 | DSP0280 1.1.0, section 10.1.1.1, Table 2, page 29: PTTI Admin 0xFF, PTTI Vendor Defined Admin 0xF1, Test Messages 0x00-0x7F (the MCTP message types of DSP0239); section 10.1.2, Table 3, pages 29-31: 0x00 SUCCESS, 0x01 TIMEOUT, 0x02 INVALID_PROTOCOL (an unsupported Protocol Type such as MCTP Control (0) or NC-SI pass-through (3)), 0x03 TRANSPORT_ERROR, 0x04 PHYSICAL_ERROR, 0x05 AUTHENTICATION_ERROR, 0x06 PRIVILEGE_ERROR; codes 0x80 and higher are reserved for command-specific responses (page 29) | `find DSP0280 "Protocol Types"`, `table DSP0280 --page 29` (Table 3 joins pages 29-31) |

## Catalog additions of 2026-11-17

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G114 | What the OData-Version and OData-MaxVersion headers require of client and service | ODATA-PROTOCOL 4.0 Errata 03 | ODATA-PROTOCOL 4.0 Errata 03, section 8.1.5, pages 19-20: clients SHOULD send OData-Version on a request; when present the service MUST interpret the request by that version or fail it with a 4xx; when absent the service MUST assume the minimum of OData-MaxVersion (if given) and the highest version it understands; services MUST send OData-Version on every response and the client MUST read the response by it; section 8.2.7, page 21: clients SHOULD send OData-MaxVersion, the response's OData-Version MUST then be less than or equal to it, and without it the service SHOULD assume the highest version it supports | `section ODATA-PROTOCOL "OData-Version"`, `page ODATA-PROTOCOL 19 --to 21` |
| G115 | $expand: which query options can be nested inside it, and how $levels, /$ref, /$count and * work | ODATA-URL 4.0 Errata 03 | ODATA-URL 4.0 Errata 03, section 5.1.2, pages 36-38: options go in parentheses after the navigation property, separated by semicolons, and may be $filter, $select, $orderby, $skip, $top, $count, $search and $expand (Example 93, `Products($filter=DiscontinuedDate eq null)`); a navigation property MUST NOT appear in more than one expandItem; `/$count` returns only the number of related entities, narrowed by $filter or $search (Examples 94-95); `/$ref` returns entity references instead of entities (Examples 96-98); $levels expands a cyclic navigation property recursively, a positive integer or `max` (Example 99, `ReportsTo($levels=3)`); `*` expands every declared and dynamic navigation property, `*/$ref` gives references to all, `*` combines with $levels, and explicitly named properties take precedence over `*` (page 38, Examples 100-101) | `section ODATA-URL 5.1.2`, `page ODATA-URL 36 --to 38` |
| G116 | CSDL EntityType: its attributes and what an edm:Key may reference | ODATA-CSDL 4.0 Errata 03 | ODATA-CSDL 4.0 Errata 03, section 8.1, pages 29-30: edm:EntityType holds zero or more edm:Property and edm:NavigationProperty and at most one edm:Key; Name (required, a SimpleIdentifier unique in its namespace), BaseType (QualifiedName; the key and properties are inherited, no inheritance cycle), Abstract (default false; a non-abstract type MUST have or inherit a key), OpenType (default false; a type derived from an open type MUST NOT set false), HasStream (only without BaseType, default false, inherited; true makes a media entity); section 8.2, pages 30-31: a non-abstract type has exactly one edm:Key or inherits it; edm:Key holds at least one edm:PropertyRef; key properties MUST be non-nullable and of an enumeration type or Edm.Boolean, Byte, Date, DateTimeOffset, Decimal, Duration, Guid, Int16, Int32, Int64, SByte, String or TimeOfDay (or a type definition on one of them) | `section ODATA-CSDL 8`, `page ODATA-CSDL 29 --to 31` |
| G117 | The odata.metadata levels and the control information each one keeps | ODATA-JSON 4.0 Errata 03 | ODATA-JSON 4.0 Errata 03, section 3.1, pages 10-11: odata.metadata is a format parameter of the Accept header (or $format); section 3.1.1: minimal is the default, the service SHOULD drop computable control information but MUST keep odata.context, odata.etag, odata.count (if requested), odata.nextLink and odata.deltaLink (if requested), plus any annotation whose actual value differs from the computed one; section 3.1.2, page 11: full MUST include all control information, adding odata.id, odata.readLink, odata.editLink, odata.navigationLink, odata.associationLink and odata.type (and the odata.media* annotations for streams); section 3.1.3: none SHOULD omit everything but odata.nextLink and odata.count, and is not valid on a delta request; section 4.5.1, page 15: odata.context is not returned with none and otherwise MUST be the first property of any JSON response | `section ODATA-JSON 3.1`, `page ODATA-JSON 10 --to 11`, `page ODATA-JSON 15` |

## IETF RFCs

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G118 | TLS 1.3 handshake message types and their values | RFC9846 July 2026 | RFC9846 July 2026, section 4, lines 1022-1035: HandshakeType client_hello 1, server_hello 2, new_session_ticket 4, end_of_early_data 5, encrypted_extensions 8, certificate 11, certificate_request 13, certificate_verify 15, finished 20, key_update 24, message_hash 254 (one byte, up to 255) | `section RFC9846 "Handshake Protocol"`, `page RFC9846 --lines 1014-1036` |
| G119 | TLS 1.2 record ContentType values and the version TLS 1.2 puts on the wire | RFC5246 August 2008 | RFC5246 August 2008, section 6.2.1, lines 1048-1051: change_cipher_spec 20, alert 21, handshake 22, application_data 23; line 1073: TLS 1.2 uses the version { 3, 3 } | `section RFC5246 "Record Layer"`, `page RFC5246 --lines 1044-1075`, `find RFC5246 "{ 3, 3 }"` |
| G120 | How an origin server evaluates If-Match and what it answers when the condition fails | RFC9110 June 2022 | RFC9110 June 2022, section 13.1.1, lines 5785-5871: the field is `*` or a list of entity tags compared with the strong comparison; `*` is true when a current representation exists, a list is true when any tag matches; on false the server MUST NOT perform the method and MAY answer 412 (Precondition Failed), or a 2xx when the state-changing request appears already applied (lines 5831-5841); a list holding `*` with other values is invalid | `section RFC9110 If-Match`, `page RFC9110 --lines 5785-5871` |
| G121 | The chunked transfer coding: chunk layout and how the body ends | RFC9112 June 2022 | RFC9112 June 2022, section 7.1, lines 1054-1069: chunk = chunk-size (hex digits) [chunk-ext] CRLF chunk-data CRLF; the body is any number of chunks, a last-chunk of size zero, a trailer section and a final CRLF; a recipient MUST be able to decode it (lines 1071-1072) | `section RFC9112 "Chunked Transfer Coding"`, `page RFC9112 --lines 1044-1080` |
| G122 | How the client builds Basic credentials, and why a user-id may not hold a colon | RFC7617 September 2015 | RFC7617 September 2015, section 2, lines 233-260: user-id, a single colon and the password, encoded to octets and then Base64; the default character encoding stays undefined (US-ASCII compatible); the first colon separates user-id and password, so a user-id with a colon is invalid; example `Authorization: Basic QWxhZGRpbjpvcGVuIHNlc2FtZQ==` for Aladdin / open sesame (lines 266-269) | `section RFC7617 "Basic"`, `page RFC7617 --lines 231-270` |
| G123 | How SSH encodes an mpint | RFC4251 January 2006 | RFC4251 January 2006, section 5, lines 490-499: two's complement stored as a string, 8 bits per byte, MSB first; a positive number whose top bit would be set gets a leading zero byte; unnecessary leading 0 or 255 bytes MUST NOT be included; zero is a string with no data bytes | `section RFC4251 "Data Type Representations"`, `find RFC4251 mpint`, `page RFC4251 --lines 490-512` |
| G124 | SSH user authentication message numbers | RFC4252 January 2006 | RFC4252 January 2006, section 6, lines 418-429: SSH_MSG_USERAUTH_REQUEST 50, SSH_MSG_USERAUTH_FAILURE 51, SSH_MSG_USERAUTH_SUCCESS 52, SSH_MSG_USERAUTH_BANNER 53; 60 to 79 are reserved for method-specific messages, sent only by the server | `section RFC4252 6`, `page RFC4252 --lines 412-430` |
| G125 | SSH binary packet layout and the padding rules | RFC4253 January 2006 | RFC4253 January 2006, section 6, lines 365-401: uint32 packet_length (excluding the mac and itself), byte padding_length, payload, random padding, mac; the length up to the padding is a multiple of the cipher block size or 8, whichever is larger, with at least four and at most 255 bytes of padding; section 6.1, line 426: packets of 35000 bytes or less MUST be handled | `section RFC4253 6`, `page RFC4253 --lines 363-405`, `find RFC4253 35000` |
| G126 | Fields of the SSH pty-req channel request | RFC4254 January 2006 | RFC4254 January 2006, section 6.2, lines 572-590: SSH_MSG_CHANNEL_REQUEST, recipient channel, string "pty-req", want_reply, TERM value, width and height in characters and in pixels, encoded terminal modes (section 8); zero dimensions are ignored and character dimensions override pixel ones | `section RFC4254 "Pseudo-Terminal"`, `page RFC4254 --lines 567-591` |
| G127 | How SNMPv3 USM localizes a user's key for one engine | RFC3414 December 2002 | RFC3414 December 2002, section 2.6, lines 1192-1215: the password becomes Ku (Appendices A.2.1 and A.2.2); Kul is the hash of Ku, then the authoritative engine's snmpEngineID, then Ku again, with the hash of the user's authentication protocol (MD5 or SHA here) | `section RFC3414 "Key Localization"`, `page RFC3414 --lines 1192-1215` |
| G128 | SNMP PDU error-status values | RFC3416 December 2002 | RFC3416 December 2002, section 3, lines 406-427: noError 0, tooBig 1, noSuchName 2, badValue 3, readOnly 4 (the three for proxy compatibility), genErr 5, noAccess 6, wrongType 7, wrongLength 8, wrongEncoding 9, wrongValue 10, noCreation 11, inconsistentValue 12, resourceUnavailable 13, commitFailed 14, undoFailed 15, authorizationError 16, notWritable 17, inconsistentName 18 | `find RFC3416 noSuchName`, `page RFC3416 --lines 400-432` |
| G129 | Syslog PRI: facility and severity codes and how PRI is computed | RFC5424 March 2009 | RFC5424 March 2009, section 6.2.1, lines 497-589: PRI is `<` PRIVAL `>`; facilities 0-23 (Table 1, 4 security/authorization, 16-23 local0-local7), severities 0 Emergency to 7 Debug (Table 2); PRIVAL = facility x 8 + severity, so local4 Notice is <165>; no leading zeros except <0> | `section RFC5424 6.2.1`, `page RFC5424 --lines 497-590` |
| G130 | NTP header: leap indicator and mode values | RFC5905 June 2010 | RFC5905 June 2010, section 7.3, lines 1089-1140: LI 0 no warning, 1 last minute has 61 seconds, 2 has 59 seconds, 3 unknown (clock unsynchronized) (Figure 9); VN is 4; mode 0 reserved, 1 symmetric active, 2 symmetric passive, 3 client, 4 server, 5 broadcast, 6 NTP control message, 7 private use (Figure 10) | `section RFC5905 "Packet Header Variables"`, `page RFC5905 --lines 1089-1142` |
| G131 | DHCP message fields and their sizes | RFC2131 March 1997 | RFC2131 March 1997, section 2, Table 1, lines 519-553: op 1 (1 BOOTREQUEST, 2 BOOTREPLY), htype 1, hlen 1, hops 1, xid 4, secs 2, flags 2, ciaddr 4, yiaddr 4, siaddr 4, giaddr 4, chaddr 16, sname 64, file 128, options variable; section 3, line 687: the options field starts with the magic cookie 99, 130, 83, 99 | `section RFC2131 "Protocol Summary"`, `page RFC2131 --lines 518-553`, `find RFC2131 "99, 130, 83 and 99"` |
| G132 | DHCPv6 message types and their codes | RFC9915 January 2026 | RFC9915 January 2026, section 7.3, lines 983-1072: SOLICIT 1, ADVERTISE 2, REQUEST 3, CONFIRM 4, RENEW 5, REBIND 6, REPLY 7, RELEASE 8, DECLINE 9, RECONFIGURE 10, INFORMATION-REQUEST 11, RELAY-FORW 12, RELAY-REPL 13 | `section RFC9915 "DHCP Message Types"`, `page RFC9915 --lines 983-1072` |
| G133 | WebSocket frame opcodes | RFC6455 December 2011 | RFC6455 December 2011, section 5.2, lines 1575-1595: 4-bit opcode, an unknown one fails the connection; 0x0 continuation, 0x1 text, 0x2 binary, 0x3-0x7 reserved non-control, 0x8 close, 0x9 ping, 0xA pong, 0xB-0xF reserved control | `section RFC6455 "Base Framing Protocol"`, `page RFC6455 --lines 1574-1598` |
| G134 | RFB client-to-server message types | RFC6143 March 2011 | RFC6143 March 2011, section 7.5, lines 700-717: 0 SetPixelFormat, 2 SetEncodings, 3 FramebufferUpdateRequest, 4 KeyEvent, 5 PointerEvent, 6 ClientCutText; other types exist but are not publicly documented and need a server confirmation first | `section RFC6143 "Client-to-Server Messages"`, `page RFC6143 --lines 698-730` |

## Catalog additions of 2026-12-03

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G135 | The OBMF-ICP message header: its fields, who the OBMF-ICP Host is, and the generic status codes | OBMF-ICP 1.0.0 | OBMF-ICP 1.0.0, section 4.2, page 17: the OBMF-ICP Host is always the BMC, the OBMF-ICP Device a component it manages (host SoC, bridge, NIC, GPU); section 5.1, Table 3, page 26: byte 0 the OBMF-ICP Channel number (channel zero is reserved for discovery, section 5.15); byte 1 bits [6:0] Status, the response status code when RqResp = 1 and reserved 0 in a request; byte 1 bit [7] RqResp, 0 request, 1 response; bytes 3:2 Size, the payload size in bytes; bytes N:4 Payload, whose size is set by the transport layer message; section 5.2, Table 4, page 26: 0x00-0x3F generic and 0x40-0x7F channel-specific codes; 0x00 Success, 0x01 Invalid command or parameter for this channel, 0x02 Request timeout, 0x03 Channel not ready / busy, 0x04 Channel permanent error, 0x05 Unknown OBMF-ICP Channel / Channel not supported, 0x06 Request size not supported, 0x07-0x3F Reserved | `section OBMF-ICP 4.2`, `table OBMF-ICP --page 26`, `page OBMF-ICP 17` |
| G136 | The USB interface descriptor of an OBMF-ICP device: class, subclass, protocol and endpoints | OBMF-ICP-USB 1.0 | OBMF-ICP-USB 1.0, section 5, page 9: OBMF-ICP over USB MUST use bInterfaceClass 0xEF (Miscellaneous) with bInterfaceSubClass 0x09, assigned by USB-IF; section 5.1, pages 9-10 (a table with no number): bLength 0x09, bDescriptorType 0x04 (INTERFACE), bAlternateSetting 0x00, bNumEndpoints 0x02, 0x03 or 0x04 (Bulk IN and Bulk OUT mandatory, Interrupt IN and Interrupt OUT optional), bInterfaceClass 0xEF, bInterfaceSubClass 0x09, bInterfaceProtocol 0x01 (this specification, version 1.x), iInterface the index of the string descriptor "OCP OBMF" | `section OBMF-ICP-USB 5.1`, `table OBMF-ICP-USB --page 9`, `page OBMF-ICP-USB 9` |

## Catalog additions of 2026-12-27

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G137 | Which DMTF specifications make up PLDM, and which papers model a device in it | DSP2015 2.3.0 | DSP2015 2.3.0, section 10.2.1, pages 24-25: PLDM Base DSP0240, over MCTP DSP0241, IDs and Codes DSP0245, State Set DSP0249, FRU Data DSP0257, SMBIOS Data Transfer DSP0246, BIOS Control and Configuration DSP0247, Platform Monitoring and Control DSP0248, Firmware Update DSP0267, Redfish Device Enablement DSP0218, File Transfer DSP0242; modeling: NIC DSP2054, Accelerator DSP2061, CXL Memory DSP2067, Host SoC DSP2070 (not on DMTF's published page on 2026-12-22) | `section DSP2015 10.2.1`, `page DSP2015 24 --to 25` |
| G138 | The bytes of a Get Endpoint UUID request over SMBus and of its response | DSP2037 1.0.0 | DSP2037 1.0.0, section 4.1.2.1, Table 19, page 21: destination slave address 0x92, command code 0x0F, byte count 8, source slave address 0x21; destination EID 0x0A, source EID 0x08, SOM 1, EOM 1, packet sequence 3, TO 1, message tag 3; message type 0 (MCTP Control); Rq 1, D 0, instance ID 25, command code 03 (Get Endpoint UUID); PEC 0x89; section 4.1.2.2, Table 20, page 22: 0x20, 0x0F, byte count 25, 0x93; destination EID 0x08, source EID 0x0A, sequence 0, TO 0, tag 3; Rq 0, instance ID 25, command code 03, completion code 00, then the 16 UUID bytes 07 75 C0 52 19 D4 E0 11 4D BC 00 A0 C9 00 00 00; PEC 0xC7. An example: DSP0236 defines the command, DSP0237 the binding | `section DSP2037 4.1.2`, `table DSP2037 --page 21`, `table DSP2037 --page 22`, `render DSP2037 --page 21`, `render DSP2037 --page 22` (the Byte n labels and the Rq, D and R bits) |
| G139 | Which PLDM entity type a NIC and its parts take | DSP2054 1.0.0 | DSP2054 1.0.0, section 6.4, Table 2, page 22: communication channel 6, NIC 68 (62 when it is a LOM, note 1), network controller 144, connector 185, cable 187, QSFP module 214, Ethernet port 300; notes 2 to 5: the port type follows the network in use and the module type the module fitted, Ethernet and QSFP being examples; the values are DSP0249's except the QSFP one: in DSP0249 1.4.0 (page 35) 214 is OSFP and the QSFP kinds are 210 to 213 | `section DSP2054 6.4`, `table DSP2054 --page 22`, `page DSP2054 22` |
| G140 | Which PLDM entity type an accelerator card, its accelerator and its memory take | DSP2061 1.0.1 | DSP2061 1.0.1, section 5.5, Table 1, page 19: accelerator card 68, accelerator 149, memory module 66, chosen from DSP0249 | `section DSP2061 5.5`, `table DSP2061 --page 19` |
| G141 | Which PLDM entity types model a CXL memory device | DSP2067 1.0.0 | DSP2067 1.0.0, section 7.4, Table 2, page 22: CMB 65 (memory board), CMM 66 (memory module), CXL memory controller 143, PMIC 124 (DC-DC converter), memory slot 186, memory module such as a DIMM 66, memory media such as a DRAM die 142 (memory chip), memory unit such as a rank 11; the paper is not consistent about the DIMM: its example PDRs (Tables 18 and 19, pages 44-45) print 144, which in DSP0249 1.4.0 (pages 32 and 34) is a network controller, a memory module being 66 | `section DSP2067 7.4`, `table DSP2067 --page 22`, `table DSP2067 --page 44` |

## Catalog additions of 2026-12-28

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G142 | The maximum packet size of a USB bulk endpoint at each speed | USB-2.0 2.0 | USB-2.0 2.0, section 5.8.3, page 81: 8, 16, 32 or 64 bytes at full speed, 512 bytes at high speed, and no bulk endpoints at low speed; the size counts the data field of the packet only; a transfer ends when the expected amount has arrived, or with a packet shorter than wMaxPacketSize or of zero length | `section USB-2.0 5.8.3`, `page USB-2.0 81` |

## OpenBMC

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| G22 | Where bmcweb reads Chassis PowerState from | - | bmcweb master (2026-09-03), `redfish-core/lib/chassis.hpp`, D-Bus `CurrentPowerState` of `xyz.openbmc_project.State.Chassis`, four states mapped | `clone bmcweb`, `grep bmcweb CurrentPowerState`, `code bmcweb redfish-core/lib/chassis.hpp --lines 160-220` |
| G23 | How Get Device ID is registered in phosphor-host-ipmid | - | `apphandler.cpp`, `registerHandler(..., netFnApp, cmdGetDeviceId, ...)`; `cmdGetDeviceId = 0x01` in `include/ipmid/api-types.hpp` | `grep phosphor-host-ipmid cmdGetDeviceId` |
| G24 | Which pldm code sends RequestUpdate and which libpldm function encodes it | - | pldm `fw-update/device_updater.cpp` calls `encode_request_update_req`; libpldm `src/dsp/firmware_update.c`; at the OpenBMC 2.18.0 pin the pldm call sits on another line | `clone pldm --release 2.18.0`, `grep pldm encode_request_update_req --release 2.18.0` |

## Vendor SDKs

Questions on the SoC vendors' Code Trees and the upstream kernel docs they are read against, numbered V1 onwards so the G series stays with documents; answered on the date and branch each row names.

| # | Question | Document | Where the answer is | Commands |
|---|---|---|---|---|
| V1 | Where the AST2600 eSPI driver sits in Aspeed's kernel and which compatible strings it binds | - | aspeed-linux aspeed-master-v6.18 (2026-09-22), `drivers/soc/aspeed/espi/`: `aspeed-espi.c` lines 90-92 bind `aspeed,ast2500-espi`, `aspeed,ast2600-espi`, `aspeed,ast2700-espi`; the AST2600 node is in `arch/arm/boot/dts/aspeed/aspeed-g6.dtsi` line 629 | `clone aspeed-linux`, `grep aspeed-linux ast2600-espi`, `grep aspeed-linux ".compatible = " --glob 'drivers/soc/aspeed/espi/*'` |
| V2 | Which compatible strings the NPCM I2C driver binds in Nuvoton's kernel, and its bus clock ceiling | - | nuvoton-linux NPCM-6.18-OpenBMC (2026-09-22), `drivers/i2c/busses/i2c-npcm7xx.c`: lines 2718-2719 bind `nuvoton,npcm750-i2c` and `nuvoton,npcm845-i2c`; `I2C_FREQ_MAX_HZ` is `I2C_MAX_FAST_MODE_PLUS_FREQ` (1 MHz, line 264), a higher `clock-frequency` is refused (line 2187), 100 kHz when none is given | `clone nuvoton-linux`, `grep nuvoton-linux "compatible = \"nuvoton,npcm" --glob 'drivers/i2c/*'`, `grep nuvoton-linux I2C_FREQ_MAX_HZ` |
| V3 | Which defconfig builds U-Boot for the AST2600 EVB, and where its environment and kernel sit in SPI flash | - | aspeed-u-boot aspeed-master-v2023.10 (2026-09-22), `configs/evb-ast2600_defconfig` (`CONFIG_TARGET_EVB_AST2600`, device tree `ast2600-evb`): environment at flash offset `0x140000`, `0x20000` bytes (lines 15-17); `bootspi` in `include/configs/evb_ast2600.h` line 19 reads the kernel FIT from `0x20160000` in the flash window | `clone aspeed-u-boot`, `grep aspeed-u-boot TARGET_EVB_AST2600`, `code aspeed-u-boot configs/evb-ast2600_defconfig`, `code aspeed-u-boot include/configs/evb_ast2600.h` |
| V4 | Which sysfs attributes the upstream PECI cputemp hwmon driver exposes | - | linux dev-6.18 (2026-09-22), `Documentation/hwmon/peci-cputemp.rst`: `temp1` Die and `temp2` DTS (`_label`, `_input`, `_max`, `_crit`, `_crit_hyst`), `temp3` Tcontrol (`_label`, `_input`, `_crit`), `temp4` Tthrottle and `temp5` Tjmax (`_label`, `_input`), `temp6` onwards one per core (`_label` "Core X", `_input`); all in millidegree Celsius | `clone linux`, `code linux Documentation/hwmon/peci-cputemp.rst` |

## Named table checks

| Table | Command | Expected |
|---|---|---|
| IPMI 2.0 Table 5-1 Network Function Codes | `table IPMI --page 68` | one Logical Table, pages 67-68, header once |
| IPMI 2.0 Table G-1 Command Number Assignments and Privilege Levels | `table IPMI --page 615` | one Logical Table, pages 613-617, 213 rows |
| IPMI 2.0 Table 42-3 Sensor Type Codes | `table IPMI --page 540` | one Logical Table, pages 531-544, 48 rows; the row cut at 535/536 joined |
| DSP0248 Table 87 GetPDR command format (cell boxes since 1.4.0) | `table DSP0248 --page 172` | pages 171-172, 15 rows, no repeated header (1.3.1's Table 69 was ruled, pages 122-123, its `(continued)` header row dropped) |
| DSP0239 Table 1 MCTP Message Types (cell boxes, no ruling lines) | `table DSP0239 --page 13` | one Logical Table, pages 13-14, 14 rows; the `table:` line says `cells (no ruling lines)` |
| DSP0274 Table 4 SPDM request codes (cell boxes) | `table DSP0274 --page 39` | pages 39-41, 32 rows, the header repeated on each page dropped |
| DSP2053 the property guide (one cell-box table over the whole document) | `table DSP2053 --page 220` | a `note:` line, then only the rows that start on page 220; `--all-rows` prints all 4406; PowerDistribution (Actions > PowerControl (Action)) ends page 220 and OutletGroup starts page 221 as rows of their own |

## Spec versus code

Chassis PowerState as a two-part answer: the schema allows seven values,
bmcweb maps four D-Bus states onto On, Off, PoweringOff and PoweringOn;
Paused, Sleeping and Hibernating are never produced. The difference is a
finding, not an error.

## Freshness

`check` against the publishers on 2026-09-04: every DMTF document
current; NVMe lists Management Interface 2.2 and NVMe over PCIe Transport
1.4 (added to the catalog with `refresh --write`); the OCP wiki lists
M-CRPS 1.06 as a Google Drive link, which the catalog recorded in the
document's notes until a download URL existed (on 2026-09-22 the file's
Google Drive direct download became the 1.06 URL, and G34 moved to
1.06). DC-SCM Rev 2.2 Ver 1.0 has been in the catalog as a direct
opencompute.org PDF since M8a; only Rev 2.0 Ver 1.0 remains a Google
Drive link, listed so that `fetch` prints the browser instruction and
`check DC-SCM` reports current.

`refresh` on 2026-09-22 found eleven DMTF versions published on
2026-09-07 and 2026-09-14: DSP0236 1.4.0, DSP0134 3.10.0, DSP0240 1.2.1,
DSP0266 1.24.1 and 1.25.0, and 2026.2 of DSP8010, DSP0268, DSP2046,
DSP2053, DSP2065 and DSP8011. They were added with `refresh --write`, each
was fetched and extracted, and the rows of those ten documents (G8, G11,
G17, G18, G74, G75, G76, G79, G80, G101) were re-checked on the newest
version. G80 and G101 changed with the documents (the property name
argument is now quoted, Base 1.24.0), and G79 gained PowerDistribution;
the other rows hold, some on new pages.

`refresh` on 2026-10-18 found two DMTF versions: DSP0283 1.1.1
(2026-10-08) and DSP0248 1.4.0 (2026-10-12), added with `refresh --write
--skip-source ocp`, each fetched and extracted, `check` current. G51
holds on DSP0283 1.1.1 (same section, table and pages). DSP0248 1.4.0
renumbers its sections and tables and draws them as cell boxes: G13's
GetPDR is section 30.2.1, Table 87, pages 171-172, and the command
numbers are Table 95, page 189; G15's GetSensorReading is Table 32, page
102 (the earlier row's "Table 33" was SetSensorThresholds in 1.3.1; the
command format was Table 31 there). The same `refresh` could not read
the OCP wiki rows of DC-SCM and the seven DC-MHS documents (`no row
starting with` the catalog's title: the wiki tables changed shape), so
those eight are unchecked since 2026-09-22 until the scanner is updated.
Later that day the listings moved to the project pages that replaced the
wiki (`/projects/server/data-center-secure-container-module/` and
`/projects/server/mhs/dc-mhs-specs-and-designs/`, same tables), and
`check` on the eight printed `current` again.

On 2026-10-21 DSP0251 1.0.0 (2026-10-12) was added as a new document.
DSP0248 1.4.0 moved the PDR definitions there (clause 31, page 185) and
points to it for the sensor conversion formula (19.2, page 95); the
catalog had no entry, and `refresh` and `check` only look for new
versions of listed documents, so neither could report it. It fetches via
direct and extracts (94 pages, Outline from bookmarks), `check` prints
`current`, and G103 verifies it. DSP0248 lists it in `searched_with`, so
`find DSP0248` also searches DSP0251.

On 2026-10-21 five more documents were added: DSP0282 1.1.0 (MMBI),
DSP0293 1.0.0 (Standards Body and Vendor Header Registry), DSP0288
1.4.0 (CXL to Redfish Mapping), DSP2058 1.3.0 (SPDM Architecture White
Paper) and NVME-NVM 1.3 (NVM Command Set). The four DMTF ones were among
the BMC-related ids that the `unlisted` report of `refresh` named; the
NVM Command Set came up beside the three NVMe specifications the catalog
held. Each newest version fetches via direct and extracts with an
Outline from its bookmarks, `check` prints `current` for all five, and
G104 to G108 verify them. Their limits record what `table` does not
read: rows of DSP0282's Table 1 that a page break cuts and NVME-NVM's
Figure 123 in five parts (one table since 2026-11-09, T69).

On 2026-11-08 two more were added: DSP0285 1.1.0 (RedPath) and DSP0294
1.0.0 (DMTF Authorization Policy, the policy structures that SPDM
Authorization, DSP0289, carries). Both were among the not-taken ids the
2026-10-21 review left for a next batch. Each newest version fetches via
direct and extracts with an Outline from its bookmarks (13 pages and 10
entries; 20 pages and 26 entries), `check` prints `current` for both,
and G109 and G110 verify them. Every captioned table prints its own
caption, so neither has limits.

On 2026-11-09 three more were added: DSP0220 1.0.1 (FRU Data), DSP0244
1.2.0 (IPMI PET to Platform Message Registry Mapping) and DSP0280 1.1.0
(PMCI Test Tools Interface), the three specifications that review left
not taken; its white papers stay in `not_taken`. Each newest version fetches via direct and extracts
with an Outline from its bookmarks (23 pages and 36 entries; 53 and 53;
71 and 77), `check` prints `current` for all three, and G111 to G113
verify them. DMTF's page dates DSP0244 1.1.0 2010-11-02, after 1.2.0;
its cover reads 2009-11-02, which the catalog records. DSP0220's limit
records Table 1, whose spanning first column `table` does not read.

On 2026-11-17 the four OData 4.0 documents DSP0266 cites were added in a
new family: ODATA-PROTOCOL (Part 1), ODATA-URL (Part 2), ODATA-CSDL
(Part 3) and ODATA-JSON (JSON Format), each as the OASIS Standard of
2014-02-24 and the Plus Errata 03 edition of 2016-06-02. OData 4.01 is
left out because Redfish still cites 4.0. All eight versions fetch via
direct and extract with an Outline read from the contents pages (69
pages and 176 entries, 73 and 130; 42 and 106, 44 and 38; 83 and 202, 86
and 190; 42 and 61, 47 and 61), and G114 to G117 verify the Errata 03
editions. Those editions' contents lists stop at the third heading
level, which the limits of the first three record. `check` reports that
they have no publisher listing: their versions are kept by hand, like
NIST's.

On 2026-12-03 OCP's Open Boot and Management Framework was added in a
new family: OBMF-ICP (0.7, 0.7.1, 1.0.0) and its USB binding
OBMF-ICP-USB (0.7, 0.71, 1.0), with the dates the workstream's GitHub
wiki gives. The 1.0 releases come from opencompute.org, the earlier ones
from the ocp-obmf repository at a pinned commit; the USB 1.0 Release
Candidate and DSP0295 (the MCTP binding, a DMTF Work in Progress) are
left out. All six versions fetch via direct and extract (56 pages and
100 bookmark entries, 56 and 100, 81 and 84; 9 pages and 16 contents
entries, 9 and 16, 18 and 30 bookmark entries); `table` finds all 87
numbered tables of OBMF-ICP 1.0.0, and G135 and G136 verify the 1.0
releases. The USB binding's tables carry no number, which its limits
record. `check` reports both as having no publisher listing.

On 2026-12-27 five DMTF white papers left `not_taken`: DSP2015 (PMCI
architecture, 1.0.0 to 2.3.0), DSP2037 (MCTP packets and NC-SI over
MCTP) and the PLDM modeling papers DSP2054 (NIC), DSP2061 (accelerator,
1.0.0 and 1.0.1) and DSP2067 (CXL memory). Their notes say that the
specifications hold the definitions. DSP2016, a 2007 overview of MCTP,
stays out: DSP0236 covers it. All ten versions fetch via direct, print
their version on the cover (DSP2015 1.0.0 prints 1.0.0a) and extract with
an Outline (the newest ones: 29 pages and 32 entries, 41 and 78, 54 and
67, 39 and 70, 46 and 79).
`table` was run over every page of the newest versions and compared with
the pages; the limits name what it reads wrongly, mostly PDR diagrams
drawn as boxes. G137 to G141 verify the newest versions.

On 2026-12-28 the USB 2.0 specification was added in a new family, as the
one open document the tool does not download: usb.org offers it inside a
ZIP. The PDF from that ZIP, registered with `add`, extracts with an
Outline (650 pages, 624 entries); `table` was run over every page and
finds all 83 numbered tables, and the limits name what it reads wrongly.
The errata and ECNs in the same ZIP are separate PDFs and are not in the
catalog. G142 verifies it. `check` lists it as unchecked, like the other
manual documents.
