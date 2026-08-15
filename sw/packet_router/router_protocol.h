#ifndef ROUTER_PROTOCOL_H
#define ROUTER_PROTOCOL_H

#include <stdint.h>

#define ROUTER_MAGIC             UINT32_C(0x504B5452)
#define ROUTER_HEADER_BYTES      UINT16_C(32)
#define ROUTER_UDP_PORT          UINT16_C(5001)
#define ROUTER_MAX_PAYLOAD_BYTES UINT32_C(1440)

#define ROUTER_FLAG_ECHO         UINT8_C(0x01)
#define ROUTER_FLAG_ACK          UINT8_C(0x80)

typedef enum {
    ROUTE_PL_BRAM = 0,
    ROUTE_XRAM = 1,
    ROUTE_SOFTWARE = 2,
    ROUTE_DROP = 3,
    ROUTE_COUNT = 4
} router_destination_t;

#if defined(__GNUC__)
#define ROUTER_PACKED __attribute__((packed))
#else
#define ROUTER_PACKED
#endif

/* Multi-byte fields are little-endian, matching the original PKTR demo. */
typedef struct ROUTER_PACKED {
    uint32_t magic;
    uint32_t sequence;
    uint8_t route;
    uint8_t flags;
    uint16_t header_bytes;
    uint32_t payload_bytes;
    uint64_t host_tx_ns;
    uint64_t board_proc_cycles;
} router_header_t;

typedef char router_header_must_be_32_bytes[(sizeof(router_header_t) == 32U) ? 1 : -1];

#endif
