#include <string.h>

#include "lwip/init.h"
#include "lwip/inet.h"
#include "lwip/pbuf.h"
#include "lwip/udp.h"
#include "netif/xadapter.h"
#include "packet_router.h"
#include "platform.h"
#include "platform_config.h"
#include "xil_printf.h"

#define DEFAULT_IP_ADDRESS "192.168.10.10"
#define DEFAULT_IP_MASK    "255.255.255.0"
#define DEFAULT_GW_ADDRESS "192.168.10.1"

static struct netif g_netif;
static struct udp_pcb *g_router_pcb;
static uint8_t g_rx_buffer[ROUTER_HEADER_BYTES + ROUTER_MAX_PAYLOAD_BYTES];

static void assign_static_ip(ip_addr_t *ip, ip_addr_t *mask, ip_addr_t *gw)
{
    (void)inet_aton(DEFAULT_IP_ADDRESS, ip);
    (void)inet_aton(DEFAULT_IP_MASK, mask);
    (void)inet_aton(DEFAULT_GW_ADDRESS, gw);
}

static void print_ip(const char *label, const ip_addr_t *ip)
{
    xil_printf("%s%d.%d.%d.%d\r\n", label,
        ip4_addr1(ip), ip4_addr2(ip), ip4_addr3(ip), ip4_addr4(ip));
}

static void print_stats(void)
{
    router_stats_t stats;
    packet_router_get_stats(&stats);
    xil_printf("pkts=%lu bytes=%lu pl=%lu xram=%lu sw=%lu drop=%lu "
               "reject=%lu gaps=%lu crc=%08lx\r\n",
        (unsigned long)stats.packets,
        (unsigned long)stats.bytes,
        (unsigned long)stats.route_packets[ROUTE_PL_BRAM],
        (unsigned long)stats.route_packets[ROUTE_XRAM],
        (unsigned long)stats.route_packets[ROUTE_SOFTWARE],
        (unsigned long)stats.route_packets[ROUTE_DROP],
        (unsigned long)stats.rejected,
        (unsigned long)stats.sequence_gaps,
        (unsigned long)stats.software_crc32);
}

static void receive_packet(
    void *argument __attribute__((unused)),
    struct udp_pcb *pcb,
    struct pbuf *packet,
    const ip_addr_t *source_address,
    u16_t source_port)
{
    router_header_t ack;
    router_status_t status;
    struct pbuf *reply;

    if (packet == NULL) {
        return;
    }
    if (packet->tot_len > sizeof(g_rx_buffer)) {
        pbuf_free(packet);
        return;
    }
    if (pbuf_copy_partial(packet, g_rx_buffer, packet->tot_len, 0U) !=
        packet->tot_len) {
        pbuf_free(packet);
        return;
    }

    status = packet_router_process(g_rx_buffer, packet->tot_len, &ack);
    if ((status == ROUTER_OK) && ((ack.flags & ROUTER_FLAG_ECHO) != 0U)) {
        reply = pbuf_alloc(PBUF_TRANSPORT, sizeof(ack), PBUF_RAM);
        if (reply != NULL) {
            if (pbuf_take(reply, &ack, sizeof(ack)) == ERR_OK) {
                (void)udp_sendto(pcb, reply, source_address, source_port);
            }
            pbuf_free(reply);
        }
    }
    pbuf_free(packet);
}

static int start_router(void)
{
    err_t result;

    g_router_pcb = udp_new();
    if (g_router_pcb == NULL) {
        xil_printf("ERROR: unable to allocate UDP PCB\r\n");
        return -1;
    }
    result = udp_bind(g_router_pcb, IP_ADDR_ANY, ROUTER_UDP_PORT);
    if (result != ERR_OK) {
        xil_printf("ERROR: UDP bind on port %d failed: %d\r\n",
                   ROUTER_UDP_PORT, result);
        udp_remove(g_router_pcb);
        g_router_pcb = NULL;
        return -1;
    }
    udp_recv(g_router_pcb, receive_packet, NULL);
    return 0;
}

int main(void)
{
    uint8_t mac_address[] = {0x02, 0x00, 0x00, 0x38, 0x50, 0x02};
    u64 last_stats_ms;

    init_platform();
    xil_printf("\r\nVEK385 standalone/lwIP PL-Ethernet packet router\r\n");
    xil_printf("Ingress: AXI Ethernet RGMII / PL GEM0 / J53B; PHY address 0x02\r\n");

    packet_router_init();
    lwip_init();
    if (xemac_add(&g_netif, NULL, NULL, NULL, mac_address,
                  PLATFORM_EMAC_BASEADDR) == NULL) {
        xil_printf("ERROR: unable to add AXI Ethernet PL GEM0 to lwIP\r\n");
        cleanup_platform();
        return -1;
    }
    netif_set_default(&g_netif);
    netif_set_up(&g_netif);
    assign_static_ip(&g_netif.ip_addr, &g_netif.netmask, &g_netif.gw);

    print_ip("IP:      ", &g_netif.ip_addr);
    print_ip("Mask:    ", &g_netif.netmask);
    print_ip("Gateway: ", &g_netif.gw);
    xil_printf("Routes: 0=PL BRAM, 1=LPDDR5X, 2=software CRC, 3=drop\r\n");
    if (start_router() != 0) {
        cleanup_platform();
        return -1;
    }
    xil_printf("Packet router listening on UDP %d\r\n", ROUTER_UDP_PORT);

    last_stats_ms = get_time_ms();
    for (;;) {
        (void)xemacif_input(&g_netif);
        if ((get_time_ms() - last_stats_ms) >= 1000U) {
            print_stats();
            last_stats_ms = get_time_ms();
        }
    }
}
