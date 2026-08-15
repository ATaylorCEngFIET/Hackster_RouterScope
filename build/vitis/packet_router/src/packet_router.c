#include "packet_router.h"

#include <string.h>
#include "xil_io.h"
#include "xparameters.h"
#include "xiltimer.h"

#define PL_BRAM_BYTES 8192U
#define XRAM_RING_BYTES (1024U * 1024U)
#define SOFTWARE_BUFFER_BYTES 2048U

#if defined(XPAR_AXI_BRAM_CTRL_0_BASEADDR)
#define ROUTER_PL_BRAM_BASE ((UINTPTR)XPAR_AXI_BRAM_CTRL_0_BASEADDR)
#elif defined(XPAR_PACKET_ROUTER_AXI_BRAM_CTRL_0_BASEADDR)
#define ROUTER_PL_BRAM_BASE ((UINTPTR)XPAR_PACKET_ROUTER_AXI_BRAM_CTRL_0_BASEADDR)
#else
/* AMD's VEK385 common embedded platform maps this BRAM at 0xB0000000. */
#define ROUTER_PL_BRAM_BASE ((UINTPTR)0xB0000000U)
#endif

static uint8_t g_xram_ring[XRAM_RING_BYTES]
    __attribute__((section(".xram_buffer"), aligned(64)));
static uint8_t g_software_buffer[SOFTWARE_BUFFER_BYTES] __attribute__((aligned(64)));
static router_stats_t g_stats;
static uint32_t g_expected_sequence;
static int g_have_sequence;

static uint32_t crc32_update(uint32_t crc, const uint8_t *data, size_t length)
{
    size_t i;
    uint32_t bit;

    crc = ~crc;
    for (i = 0U; i < length; ++i) {
        crc ^= data[i];
        for (bit = 0U; bit < 8U; ++bit) {
            const uint32_t mask = (uint32_t)-(int32_t)(crc & 1U);
            crc = (crc >> 1U) ^ (UINT32_C(0xEDB88320) & mask);
        }
    }
    return ~crc;
}

static uint32_t ring_copy(
    uint8_t *ring,
    uint32_t ring_bytes,
    uint32_t offset,
    const uint8_t *source,
    uint32_t source_bytes)
{
    uint32_t first;

    if (source_bytes == 0U) {
        return offset;
    }
    first = ring_bytes - offset;
    if (first > source_bytes) {
        first = source_bytes;
    }
    memcpy(&ring[offset], source, first);
    if (source_bytes > first) {
        memcpy(ring, &source[first], source_bytes - first);
    }
    return (offset + source_bytes) % ring_bytes;
}

static uint32_t pl_bram_copy(uint32_t offset, const uint8_t *source, uint32_t source_bytes)
{
    uint32_t i;

    for (i = 0U; i < source_bytes; ++i) {
        Xil_Out8(ROUTER_PL_BRAM_BASE + offset, source[i]);
        offset++;
        if (offset == PL_BRAM_BYTES) {
            offset = 0U;
        }
    }
    return offset;
}

void packet_router_init(void)
{
    memset(&g_stats, 0, sizeof(g_stats));
    memset(g_xram_ring, 0, sizeof(g_xram_ring));
    memset(g_software_buffer, 0, sizeof(g_software_buffer));
    g_expected_sequence = 0U;
    g_have_sequence = 0;
}

router_status_t packet_router_process(
    const uint8_t *datagram,
    size_t datagram_bytes,
    router_header_t *ack_header)
{
    router_header_t header;
    const uint8_t *payload;
    XTime started;
    XTime finished;

    if ((datagram == NULL) || (datagram_bytes < sizeof(header))) {
        g_stats.rejected++;
        return ROUTER_BAD_LENGTH;
    }

    memcpy(&header, datagram, sizeof(header));
    if (header.magic != ROUTER_MAGIC) {
        g_stats.rejected++;
        return ROUTER_BAD_MAGIC;
    }
    if ((header.header_bytes != ROUTER_HEADER_BYTES) ||
        (header.payload_bytes > ROUTER_MAX_PAYLOAD_BYTES) ||
        (datagram_bytes != ((size_t)header.header_bytes + header.payload_bytes))) {
        g_stats.rejected++;
        return ROUTER_BAD_HEADER;
    }
    if (header.route >= ROUTE_COUNT) {
        g_stats.rejected++;
        return ROUTER_BAD_ROUTE;
    }

    payload = datagram + header.header_bytes;
    XTime_GetTime(&started);

    switch ((router_destination_t)header.route) {
    case ROUTE_PL_BRAM:
        g_stats.pl_bram_write_offset = pl_bram_copy(
            g_stats.pl_bram_write_offset, payload, header.payload_bytes);
        break;
    case ROUTE_XRAM:
        g_stats.xram_write_offset = ring_copy(
            g_xram_ring, XRAM_RING_BYTES, g_stats.xram_write_offset,
            payload, header.payload_bytes);
        break;
    case ROUTE_SOFTWARE: {
        uint32_t retained = header.payload_bytes;
        if (retained > SOFTWARE_BUFFER_BYTES) {
            retained = SOFTWARE_BUFFER_BYTES;
        }
        memcpy(g_software_buffer, payload, retained);
        g_stats.software_crc32 = crc32_update(0U, payload, header.payload_bytes);
        break;
    }
    case ROUTE_DROP:
        break;
    default:
        g_stats.rejected++;
        return ROUTER_BAD_ROUTE;
    }

    XTime_GetTime(&finished);

    if (g_have_sequence && (header.sequence != g_expected_sequence)) {
        g_stats.sequence_gaps++;
    }
    g_expected_sequence = header.sequence + 1U;
    g_have_sequence = 1;
    g_stats.packets++;
    g_stats.bytes += header.payload_bytes;
    g_stats.route_packets[header.route]++;

    if (ack_header != NULL) {
        *ack_header = header;
        ack_header->flags |= ROUTER_FLAG_ACK;
        ack_header->board_proc_cycles = (uint64_t)(finished - started);
    }
    return ROUTER_OK;
}

void packet_router_get_stats(router_stats_t *snapshot)
{
    if (snapshot != NULL) {
        *snapshot = g_stats;
    }
}

const char *packet_router_status_string(router_status_t status)
{
    switch (status) {
    case ROUTER_OK: return "ok";
    case ROUTER_BAD_LENGTH: return "bad length";
    case ROUTER_BAD_MAGIC: return "bad magic";
    case ROUTER_BAD_HEADER: return "bad header";
    case ROUTER_BAD_ROUTE: return "bad route";
    default: return "unknown";
    }
}
