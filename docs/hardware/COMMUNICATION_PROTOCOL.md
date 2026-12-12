# KartVision AI - ESP32 Communication Protocol

Version: 0.5.0-dev
Phase: 5.1

## 1. Serial Interface

- Transport: USB serial
- Baud rate: 115200
- Encoding: ASCII
- Message delimiter: newline
- Carriage returns: ignored by bridge parser

## 2. Host Commands

| Command | Description |
|---|---|
| S | STOP and disarm |
| A | Request explicit neutral arming |
| D,0,0 | Neutral drive command |
| D,x,y | Steering and throttle command |

The valid firmware axis range is -127 through 127.

Current bench verification uses neutral valid
axis commands only.

## 3. Operating Modes

| Value | Mode |
|---|---|
| 0 | STOP |
| 1 | ARM pending |
| 2 | DRIVE |

DRIVE identifies an internal communication state.
It does not prove physical motion.

## 4. Binary ESP-NOW Packet

Packet size: 24 bytes

| Field | Type | Size |
|---|---|---|
| magic | uint32_t | 4 |
| session | uint32_t | 4 |
| seq | uint32_t | 4 |
| timestamp | uint32_t | 4 |
| steer | int16_t | 2 |
| throttle | int16_t | 2 |
| kind | uint8_t | 1 |
| armed | uint8_t | 1 |
| reserved | uint16_t | 2 |

Byte order: Little-endian

## 5. Packet Identifiers

Command magic: 0x4B563330
ACK magic: 0x4B564143

## 6. Command Types

| Value | Type |
|---|---|
| 0 | STOP |
| 1 | ARM |
| 2 | DRIVE |

## 7. Application Acknowledgment

The gateway returns an acknowledgment containing
the command session, sequence, timestamp and kind.

It also returns the reported arming state and
applied steering and throttle values.

The bridge validates the acknowledgment against
its outstanding command packet.

Only one application packet may be outstanding.

## 8. Bridge Status Message

Format:

STAT,mode,link,remoteArmed,sent,acked,lost,rtt,appliedS,appliedT

Example:

STAT,0,1,0,1000,1000,0,5,0,0

## 9. Status Field Definitions

| Field | Description |
|---|---|
| mode | Bridge operating mode |
| link | Recent valid acknowledgment indicator |
| remoteArmed | Last reported gateway arming state |
| sent | Total attempted packet transmissions |
| acked | Accepted application acknowledgments |
| lost | Failed or timed-out transmissions |
| rtt | Latest acknowledged round-trip latency in ms |
| appliedS | Last reported steering |
| appliedT | Last reported throttle |

## 10. Packet Counter Consistency

Outstanding packets:

sent - acked - lost

Expected outstanding count: 0 or 1.

Resolved packet delivery percentage:

100 * acked / (acked + lost)

A pending packet must not automatically be
classified as a packet loss.

## 11. Link Health

Link value 1 indicates recent valid acknowledgments.

Link value 0 indicates unavailable or unhealthy
application-level communication.

The last reported RTT, arming state and applied
axes may be stale when link health is unavailable.

A disconnected link must not be presented as
confirmation of current gateway state.

## 12. Watchdog Configuration

Host watchdog: 250 ms
Application ACK timeout: 60 ms
Gateway watchdog: 250 ms

## 13. Recovery Behavior

Communication recovery does not automatically
release STOP.

Explicit neutral arming is required before
transitioning into DRIVE mode.

## 14. Security Limitations

Current firmware uses unencrypted ESP-NOW
communication for isolated bench testing.

MAC filtering, session IDs and sequence numbers
do not provide cryptographic authentication.

Further security hardening is required before
physical vehicle integration.