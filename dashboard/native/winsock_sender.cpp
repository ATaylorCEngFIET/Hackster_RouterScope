#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include <intrin.h>

#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <exception>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#pragma comment(lib, "ws2_32.lib")

namespace {

constexpr std::uint32_t kMagic = 0x504B5452;
constexpr std::uint16_t kHeaderBytes = 32;
constexpr std::uint16_t kDefaultPort = 5001;
constexpr std::uint8_t kFlagEcho = 0x01;
constexpr std::uint8_t kFlagAck = 0x80;
constexpr std::uint32_t kMaxPayloadBytes = 1440;

#pragma pack(push, 1)
struct PacketHeader {
    std::uint32_t magic;
    std::uint32_t sequence;
    std::uint8_t route;
    std::uint8_t flags;
    std::uint16_t header_bytes;
    std::uint32_t payload_bytes;
    std::uint64_t host_tx_ns;
    std::uint64_t board_proc_cycles;
};
#pragma pack(pop)

static_assert(sizeof(PacketHeader) == kHeaderBytes, "PKTR header must be 32 bytes");

struct Config {
    std::string address = "192.168.10.10";
    unsigned short port = kDefaultPort;
    std::string route = "round-robin";
    std::uint32_t payload_bytes = 1024;
    std::uint64_t count = 10000;
    double rate_mbps = 0.0;
    bool echo = false;
    int timeout_ms = 250;
    int progress_ms = 200;
};

struct RouteStats {
    std::uint64_t sent = 0;
    std::uint64_t acked = 0;
    std::uint64_t bytes = 0;
};

struct Metrics {
    std::uint64_t sent = 0;
    std::uint64_t acked = 0;
    long double rtt_sum_us = 0.0;
    double rtt_min_us = std::numeric_limits<double>::infinity();
    double rtt_max_us = 0.0;
    long double cycles_sum = 0.0;
    std::array<RouteStats, 4> routes{};
    int last_route = 0;
};

class WinsockRuntime {
public:
    WinsockRuntime() {
        WSADATA data{};
        const int result = WSAStartup(MAKEWORD(2, 2), &data);
        if (result != 0) {
            throw std::runtime_error("WSAStartup failed: " + std::to_string(result));
        }
    }
    ~WinsockRuntime() { WSACleanup(); }
    WinsockRuntime(const WinsockRuntime&) = delete;
    WinsockRuntime& operator=(const WinsockRuntime&) = delete;
};

class SocketHandle {
public:
    explicit SocketHandle(SOCKET value) : value_(value) {}
    ~SocketHandle() {
        if (value_ != INVALID_SOCKET) {
            closesocket(value_);
        }
    }
    SOCKET get() const { return value_; }
    SocketHandle(const SocketHandle&) = delete;
    SocketHandle& operator=(const SocketHandle&) = delete;

private:
    SOCKET value_;
};

std::uint64_t parse_u64(const std::string& name, const std::string& value) {
    std::size_t used = 0;
    const auto parsed = std::stoull(value, &used);
    if (used != value.size()) {
        throw std::runtime_error(name + " expects an integer");
    }
    return parsed;
}

double parse_double(const std::string& name, const std::string& value) {
    std::size_t used = 0;
    const double parsed = std::stod(value, &used);
    if (used != value.size() || !std::isfinite(parsed)) {
        throw std::runtime_error(name + " expects a finite number");
    }
    return parsed;
}

void print_help() {
    std::cout
        << "RouteScope native WinSock UDP sender\n\n"
        << "Options:\n"
        << "  --address IPv4          destination (default 192.168.10.10)\n"
        << "  --port N                UDP port (default 5001)\n"
        << "  --route round-robin|0|1|2|3\n"
        << "  --payload-bytes N       payload size 0..1440\n"
        << "  --count N               packet count\n"
        << "  --rate-mbps N           target rate; 0 is unlimited\n"
        << "  --echo                   wait for board ACK/echo packets\n"
        << "  --timeout-ms N           post-burst ACK drain time\n"
        << "  --progress-ms N          JSON progress interval\n";
}

Config parse_args(int argc, char** argv) {
    Config config;
    for (int index = 1; index < argc; ++index) {
        const std::string option = argv[index];
        if (option == "--help" || option == "-h") {
            print_help();
            std::exit(0);
        }
        if (option == "--echo") {
            config.echo = true;
            continue;
        }
        if (index + 1 >= argc) {
            throw std::runtime_error(option + " requires a value");
        }
        const std::string value = argv[++index];
        if (option == "--address") {
            config.address = value;
        } else if (option == "--port") {
            const auto parsed = parse_u64(option, value);
            if (parsed < 1 || parsed > 65535) {
                throw std::runtime_error("--port must be 1..65535");
            }
            config.port = static_cast<unsigned short>(parsed);
        } else if (option == "--route") {
            config.route = value;
        } else if (option == "--payload-bytes") {
            const auto parsed = parse_u64(option, value);
            if (parsed > kMaxPayloadBytes) {
                throw std::runtime_error("--payload-bytes must be 0..1440");
            }
            config.payload_bytes = static_cast<std::uint32_t>(parsed);
        } else if (option == "--count") {
            config.count = parse_u64(option, value);
            if (config.count == 0) {
                throw std::runtime_error("--count must be positive");
            }
        } else if (option == "--rate-mbps") {
            config.rate_mbps = parse_double(option, value);
            if (config.rate_mbps < 0.0) {
                throw std::runtime_error("--rate-mbps cannot be negative");
            }
        } else if (option == "--timeout-ms") {
            config.timeout_ms = static_cast<int>(parse_u64(option, value));
        } else if (option == "--progress-ms") {
            config.progress_ms = static_cast<int>(parse_u64(option, value));
        } else {
            throw std::runtime_error("unknown option: " + option);
        }
    }

    if (config.route != "round-robin" && config.route != "0" &&
        config.route != "1" && config.route != "2" && config.route != "3") {
        throw std::runtime_error("--route must be round-robin or 0..3");
    }
    return config;
}

std::uint8_t route_for(std::uint64_t sequence, const std::string& configured) {
    if (configured == "round-robin") {
        return static_cast<std::uint8_t>(sequence % 4);
    }
    return static_cast<std::uint8_t>(configured[0] - '0');
}

std::uint64_t unix_time_ns() {
    return static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::system_clock::now().time_since_epoch())
            .count());
}

void fill_payload(std::vector<std::uint8_t>& packet, std::uint32_t sequence) {
    for (std::size_t offset = kHeaderBytes; offset < packet.size(); ++offset) {
        const auto shift = static_cast<unsigned>((offset - kHeaderBytes) % 4) * 8U;
        packet[offset] = static_cast<std::uint8_t>((sequence >> shift) & 0xFFU);
    }
}

void pace_until(const std::chrono::steady_clock::time_point deadline) {
    constexpr auto spin_window = std::chrono::microseconds(100);
    auto now = std::chrono::steady_clock::now();
    if (deadline > now + spin_window) {
        std::this_thread::sleep_until(deadline - spin_window);
    }
    while (std::chrono::steady_clock::now() < deadline) {
        _mm_pause();
    }
}

std::size_t drain_acks(
    SOCKET sock,
    std::vector<std::uint32_t>& sent_sequences,
    std::vector<std::chrono::steady_clock::time_point>& sent_times,
    Metrics& metrics) {
    std::size_t collected = 0;
    for (;;) {
        PacketHeader reply{};
        sockaddr_in peer{};
        int peer_size = sizeof(peer);
        const int received = recvfrom(
            sock,
            reinterpret_cast<char*>(&reply),
            sizeof(reply),
            0,
            reinterpret_cast<sockaddr*>(&peer),
            &peer_size);
        if (received == SOCKET_ERROR) {
            const int error = WSAGetLastError();
            if (error == WSAEWOULDBLOCK) {
                break;
            }
            if (error == WSAECONNRESET) {
                continue;
            }
            throw std::runtime_error(
                "recvfrom failed: " + std::to_string(error));
        }
        if (received < static_cast<int>(sizeof(PacketHeader))) {
            continue;
        }
        if (reply.magic != kMagic || reply.header_bytes != kHeaderBytes ||
            !(reply.flags & kFlagAck) || reply.route > 3) {
            continue;
        }

        const std::size_t slot =
            reply.sequence & (sent_sequences.size() - 1);
        if (sent_sequences[slot] != reply.sequence) {
            continue;
        }
        sent_sequences[slot] = (std::numeric_limits<std::uint32_t>::max)();
        const double rtt_us =
            std::chrono::duration<double, std::micro>(
                std::chrono::steady_clock::now() - sent_times[slot])
                .count();
        ++metrics.acked;
        ++metrics.routes[reply.route].acked;
        metrics.rtt_sum_us += rtt_us;
        metrics.rtt_min_us = (std::min)(metrics.rtt_min_us, rtt_us);
        metrics.rtt_max_us = (std::max)(metrics.rtt_max_us, rtt_us);
        metrics.cycles_sum += static_cast<long double>(reply.board_proc_cycles);
        ++collected;
    }
    return collected;
}

void print_event(
    const char* type,
    const Metrics& metrics,
    std::uint32_t payload_bytes,
    double elapsed_s) {
    const double safe_elapsed = (std::max)(elapsed_s, 1e-9);
    const double tx_mbps =
        static_cast<double>(metrics.sent) * payload_bytes * 8.0 /
        safe_elapsed / 1'000'000.0;
    const double ack_rate =
        metrics.sent ? static_cast<double>(metrics.acked) * 100.0 /
                           static_cast<double>(metrics.sent)
                     : 0.0;
    const double rtt_avg = metrics.acked
                               ? static_cast<double>(
                                     metrics.rtt_sum_us /
                                     static_cast<long double>(metrics.acked))
                               : 0.0;
    const double cycles_avg =
        metrics.acked
            ? static_cast<double>(
                  metrics.cycles_sum / static_cast<long double>(metrics.acked))
            : 0.0;

    std::cout << std::fixed << std::setprecision(4)
              << "{\"type\":\"" << type << "\""
              << ",\"elapsed_s\":" << elapsed_s
              << ",\"sent\":" << metrics.sent
              << ",\"acked\":" << metrics.acked
              << ",\"payload_bytes\":" << payload_bytes
              << ",\"tx_mbps\":" << tx_mbps
              << ",\"ack_rate\":" << ack_rate
              << ",\"rtt_avg_us\":" << rtt_avg
              << ",\"rtt_min_us\":"
              << (metrics.acked ? metrics.rtt_min_us : 0.0)
              << ",\"rtt_max_us\":" << metrics.rtt_max_us
              << ",\"cycles_avg\":" << cycles_avg
              << ",\"last_route\":" << metrics.last_route
              << ",\"routes\":[";
    for (std::size_t route = 0; route < metrics.routes.size(); ++route) {
        if (route) {
            std::cout << ',';
        }
        const auto& item = metrics.routes[route];
        std::cout << "{\"id\":" << route << ",\"sent\":" << item.sent
                  << ",\"acked\":" << item.acked << ",\"bytes\":"
                  << item.bytes << '}';
    }
    std::cout << "]}" << std::endl;
}

int send_packets(const Config& config) {
    WinsockRuntime runtime;
    SocketHandle socket_handle(socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP));
    const SOCKET sock = socket_handle.get();
    if (sock == INVALID_SOCKET) {
        throw std::runtime_error(
            "socket failed: " + std::to_string(WSAGetLastError()));
    }

    int buffer_size = 4 * 1024 * 1024;
    setsockopt(
        sock,
        SOL_SOCKET,
        SO_SNDBUF,
        reinterpret_cast<const char*>(&buffer_size),
        sizeof(buffer_size));
    setsockopt(
        sock,
        SOL_SOCKET,
        SO_RCVBUF,
        reinterpret_cast<const char*>(&buffer_size),
        sizeof(buffer_size));
    if (config.echo) {
        u_long nonblocking = 1;
        if (ioctlsocket(sock, FIONBIO, &nonblocking) == SOCKET_ERROR) {
            throw std::runtime_error(
                "ioctlsocket failed: " + std::to_string(WSAGetLastError()));
        }
    }

    sockaddr_in destination{};
    destination.sin_family = AF_INET;
    destination.sin_port = htons(config.port);
    if (inet_pton(
            AF_INET, config.address.c_str(), &destination.sin_addr) != 1) {
        throw std::runtime_error("invalid IPv4 address: " + config.address);
    }

    constexpr std::size_t ack_window_size = 1U << 16;
    std::vector<std::uint8_t> packet(kHeaderBytes + config.payload_bytes);
    std::vector<std::uint32_t> sent_sequences(
        ack_window_size, (std::numeric_limits<std::uint32_t>::max)());
    std::vector<std::chrono::steady_clock::time_point> sent_times(
        ack_window_size);
    Metrics metrics;
    const auto started = std::chrono::steady_clock::now();
    auto next_progress = started + std::chrono::milliseconds(config.progress_ms);
    auto pacing_deadline = started;
    std::chrono::duration<double> per_packet{0.0};
    if (config.rate_mbps > 0.0) {
        per_packet = std::chrono::duration<double>(
            static_cast<double>((kHeaderBytes + config.payload_bytes) * 8) /
            (config.rate_mbps * 1'000'000.0));
    }

    for (std::uint64_t sequence64 = 0; sequence64 < config.count; ++sequence64) {
        const auto sequence = static_cast<std::uint32_t>(sequence64);
        const auto route = route_for(sequence64, config.route);
        PacketHeader header{};
        header.magic = kMagic;
        header.sequence = sequence;
        header.route = route;
        header.flags = config.echo ? kFlagEcho : 0;
        header.header_bytes = kHeaderBytes;
        header.payload_bytes = config.payload_bytes;
        header.host_tx_ns = unix_time_ns();
        std::memcpy(packet.data(), &header, sizeof(header));
        fill_payload(packet, sequence);

        const auto sent_at = std::chrono::steady_clock::now();
        for (;;) {
            const int result = sendto(
                sock,
                reinterpret_cast<const char*>(packet.data()),
                static_cast<int>(packet.size()),
                0,
                reinterpret_cast<const sockaddr*>(&destination),
                sizeof(destination));
            if (result != SOCKET_ERROR) {
                break;
            }
            const int error = WSAGetLastError();
            if (config.echo &&
                (error == WSAEWOULDBLOCK || error == WSAECONNRESET)) {
                drain_acks(sock, sent_sequences, sent_times, metrics);
                std::this_thread::yield();
                continue;
            }
            throw std::runtime_error(
                "sendto failed: " + std::to_string(error));
        }

        ++metrics.sent;
        ++metrics.routes[route].sent;
        metrics.routes[route].bytes += config.payload_bytes;
        metrics.last_route = route;

        if (config.echo) {
            const std::size_t slot = sequence & (ack_window_size - 1);
            sent_sequences[slot] = sequence;
            sent_times[slot] = sent_at;
            if ((sequence64 & 63U) == 63U) {
                drain_acks(sock, sent_sequences, sent_times, metrics);
            }
        }

        if (config.rate_mbps > 0.0) {
            pacing_deadline +=
                std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                    per_packet);
            const auto now = std::chrono::steady_clock::now();
            if (pacing_deadline > now) {
                pace_until(pacing_deadline);
            }
        }

        const auto now = std::chrono::steady_clock::now();
        if (config.progress_ms > 0 && now >= next_progress) {
            if (config.echo) {
                drain_acks(sock, sent_sequences, sent_times, metrics);
            }
            print_event(
                "progress",
                metrics,
                config.payload_bytes,
                std::chrono::duration<double>(now - started).count());
            next_progress = now + std::chrono::milliseconds(config.progress_ms);
        }
    }

    const auto send_finished = std::chrono::steady_clock::now();
    if (config.echo) {
        const std::uint64_t expected_acks = metrics.sent;
        const auto ack_deadline =
            std::chrono::steady_clock::now() +
            std::chrono::milliseconds(config.timeout_ms);
        drain_acks(sock, sent_sequences, sent_times, metrics);
        while (metrics.acked < expected_acks &&
               std::chrono::steady_clock::now() < ack_deadline) {
            if (drain_acks(sock, sent_sequences, sent_times, metrics) == 0) {
                std::this_thread::sleep_for(std::chrono::milliseconds(1));
            }
        }
        drain_acks(sock, sent_sequences, sent_times, metrics);
    }

    const double elapsed =
        std::chrono::duration<double>(send_finished - started).count();
    print_event("complete", metrics, config.payload_bytes, elapsed);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Config config = parse_args(argc, argv);
        return send_packets(config);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}

