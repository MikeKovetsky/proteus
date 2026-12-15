// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
//
// Clock the Tiny Tapeout top, including its real loader, host link and SRAMs.
// The optional controller is compiled before the bench or DUT is declared.
// Its only argument is the preceding cycle's uo_out. It returns ui_in.
#include <spanrail_host.hpp>

#include <algorithm>
#include <charconv>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

#include "Vtt_um_mikekovetsky_proteus.h"

namespace {
namespace fs = std::filesystem;
using std::runtime_error;
using std::string;
using std::string_view;
constexpr uint8_t kReset = 1;  // R S C D P = 1 0 0 0 0, bit 0 first
constexpr uint8_t kLoader = 0x20, kRoom = 0x10, kRunning = 0x40, kOverflow = 0x80;
constexpr unsigned kWarmup = 1024;

class Board {
    Vtt_um_mikekovetsky_proteus top;
    Host host{};

    // Pull Q, A and B high when released. Feed driven values back immediately,
    // including at the falling edge for machines using the alternate phase.
    void resolve(uint8_t inputs) {
        top.uio_in = (inputs | 0xe0) & (top.uio_out | ~top.uio_oe);
    }

    void clock(uint8_t ui, uint8_t inputs = kReset) {
        top.ui_in = ui;
        resolve(inputs);
        top.clk = 1;
        top.eval();
        resolve(inputs);
        top.clk = 0;
        top.eval();
    }

    void load(const string& image) {
        top.ena = 1;
        top.clk = 0;
        top.ui_in = kLoader;
        top.uio_in = kReset | 0xe0;
        top.rst_n = 0;
        top.eval();
        for (int i = 0; i < 8; ++i) clock(kLoader);
        top.rst_n = 1;
        for (int i = 0; i < 8; ++i) clock(kLoader);

        // Loader port, low nibble first, one setup clock and four hold
        // clocks per strobe edge. ROOM must stay asserted through the image.
        uint8_t wr = 0;
        for (uint8_t byte : image) {
            if (!(top.uo_out & kRoom)) throw runtime_error("loader stopped accepting bytes");
            for (int shift : {0, 4}) {
                uint8_t data = kLoader | ((byte >> shift) & 15);
                clock(data | wr);
                wr ^= 0x40;
                for (int i = 0; i < 4; ++i) clock(data | wr);
            }
        }
        // Allow the loader to zero-fill all remaining table rows.
        for (int i = 0; i < 1024; ++i) {
            clock(kLoader);
            if (top.uo_out & kRunning) return;
        }
        throw runtime_error("image did not start");
    }

public:
    Board(VerilatedContext& context, const string& image) : top(&context) {
        load(image);
        for (unsigned i = 0; i < kWarmup; ++i) step(kReset);
    }
    ~Board() { top.final(); }

    uint16_t step(uint8_t inputs) {
        clock(host.step(top.uo_out), inputs);
        if (top.uo_out & kOverflow) throw runtime_error("host link reported overflow");
        if (!(top.uo_out & kRunning)) throw runtime_error("chip stopped during capture");
        // Output data has no electrical significance while its driver is off.
        return (top.uio_oe << 8) | (top.uio_out & top.uio_oe);
    }
};

uint32_t number(string_view s) {
    uint32_t n;
    auto end = s.data() + s.size();
    auto parsed = std::from_chars(s.data(), end, n);
    if (parsed.ec != std::errc() || parsed.ptr != end || (s.size() > 1 && s.front() == '0'))
        throw runtime_error("invalid unsigned tick count");
    return n;
}

void capture(const string& image, std::istream& in, std::ostream& out) {
    string line;
    if (!std::getline(in, line) || in.eof() || line.compare(0, 7, "SR1 IN ") != 0)
        throw runtime_error("expected SR1 IN header");
    uint32_t length = number(string_view(line).substr(7));
    if (length < 144 || length > 60000000) throw runtime_error("invalid stimulus length");

    // A new top and controller per file, with the same initial power-up seed.
    VerilatedContext context;
    context.threads(1);
    context.randSeed(17);
    context.randReset(2);
    Board board(context, image);
    out << "SR1 OUT " << length << '\n';
    uint32_t tick = 0;
    uint8_t input = 0;
    uint16_t previous = 0;
    auto advance = [&](uint32_t until) {
        for (; tick < until; ++tick) {
            // An input change at t is present just before rising edge t.
            // Record the drive after this edge, without filtering or retiming.
            uint16_t drive = board.step(input);
            if (tick && drive == previous) continue;
            out << tick << ' ';
            for (int pin = 0; pin < 8; ++pin) {
                if (!(drive & (256 << pin))) out << 'Z';
                else out << ((drive & (1 << pin)) ? '1' : '0');
            }
            out << '\n';
            previous = drive;
        }
    };

    bool first = true;
    while (std::getline(in, line)) {
        size_t pos = line.find(' ');
        if (in.eof() || pos == string::npos || line.size() != pos + 6)
            throw runtime_error("expected tick and five input bits with LF");
        uint32_t next = number(string_view(line).substr(0, pos));
        uint8_t bits = 0;
        for (int pin = 0; pin < 5; ++pin) {
            char c = line[pos + 1 + pin];
            if (c != '0' && c != '1') throw runtime_error("invalid input bit");
            bits |= (c - '0') << pin;
        }
        if (first ? (next != 0 || bits != kReset) : (next <= tick || next >= length || bits == input))
            throw runtime_error("invalid initial input, timestamp or repeated vector");
        advance(next);
        first = false;
        input = bits;
    }
    if (first || !in.eof() || in.bad()) throw runtime_error("missing or unreadable input");
    advance(length);
}

void run(const string& image, const fs::path& stimulus, const fs::path& response) {
    std::ifstream in(stimulus, std::ios::binary);
    if (!in) throw runtime_error("cannot open stimulus");
    if (fs::symlink_status(response).type() != fs::file_type::not_found)
        throw runtime_error("response path already exists");
    std::ofstream out(response, std::ios::binary);
    if (!out) throw runtime_error("cannot create response");
    try {
        capture(image, in, out);
        out.close();
        if (!out) throw runtime_error("could not finish response");
    } catch (...) {
        out.close();
        fs::remove(response);
        throw;
    }
}

void batch(const string& image, const fs::path& input, const fs::path& output) {
    std::vector<fs::path> cases;
    for (const auto& entry : fs::directory_iterator(input)) {
        auto path = entry.path();
        if (path.extension() != ".stim") continue;
        string id = path.stem().string();
        if (!fs::is_regular_file(entry.symlink_status()) || id.empty() || id.size() > 64 ||
            id.find_first_not_of("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-") != string::npos)
            throw runtime_error("invalid stimulus file");
        cases.push_back(path);
    }
    if (cases.empty()) throw runtime_error("no .stim files");
    std::sort(cases.begin(), cases.end());
    if (!fs::create_directories(output) &&
        (!fs::is_directory(fs::symlink_status(output)) || !fs::is_empty(output)))
        throw runtime_error("response directory must be new or empty");
    for (const auto& path : cases) run(image, path, output / (path.stem().string() + ".resp"));
}
}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc != 4) throw runtime_error("usage: bridge IMAGE.bin STIMULUS RESPONSE");
        std::ifstream file(argv[1], std::ios::binary);
        if (!file) throw runtime_error("cannot open image");
        string image((std::istreambuf_iterator<char>(file)), {});
        if (file.bad() || image.empty() || image.size() > 4212) throw runtime_error("invalid image length");
        if (fs::is_directory(argv[2])) batch(image, argv[2], argv[3]);
        else run(image, argv[2], argv[3]);
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "SpanRail bridge: " << e.what() << '\n';
        return 1;
    }
}
