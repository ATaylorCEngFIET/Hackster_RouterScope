#ifndef PACKET_ROUTER_H
#define PACKET_ROUTER_H

#include <stddef.h>
#include <stdint.h>
#include "router_protocol.h"

typedef enum {
    ROUTER_OK = 0,
    ROUTER_BAD_LENGTH,
    ROUTER_BAD_MAGIC,
    ROUTER_BAD_HEADER,
    ROUTER_BAD_ROUTE
} router_status_t;

typedef struct {
    uint32_t packets;
    uint32_t bytes;
    uint32_t route_packets[ROUTE_COUNT];
    uint32_t rejected;
    uint32_t sequence_gaps;
    uint32_t software_crc32;
    uint32_t pl_bram_write_offset;
    uint32_t xram_write_offset;
} router_stats_t;

void packet_router_init(void);
router_status_t packet_router_process(
    const uint8_t *datagram,
    size_t datagram_bytes,
    router_header_t *ack_header);
void packet_router_get_stats(router_stats_t *snapshot);
const char *packet_router_status_string(router_status_t status);

#endif
