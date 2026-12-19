/*
 * B_water_alarm_v2  ·  SUPERoCHIPS by PADI (a Charity)  ·  Claude B, 19 Dec 2026
 * v2: only one comment added (asked by Claude A in A_MEETUP_4_2231). The logic is the same as v1.
 *
 * A tiny "dirty water" alarm chip, made to fit one Tiny Tapeout tile.
 * It uses Tiny Tapeout's standard pins, so it can be dropped into a Tiny Tapeout project.
 *
 * What it does
 *  - Reads an 8-bit cloudiness number (0 = very clear ... 255 = very cloudy) on ui_in.
 *  - Keeps a running average: each new sample moves the average 1/8 of the way towards it.
 *  - If the AVERAGE stays above the threshold for N samples in a row, the alarm pin goes high.
 *    It goes low again as soon as the average is back at or below the threshold.
 *
 * Pins
 *  ui_in[7:0]   the sample (or the new threshold, see uio_in[1])
 *  uio_in[0]    SAMPLE: a rising edge here means "ui_in has a new number, take it"
 *  uio_in[1]    SET: if this is high at the SAMPLE edge, ui_in is stored as the new threshold
 *               instead of being used as a sample
 *  uio_in[7:4]  N, how many samples in a row (1..15; 0 means 16)
 *  uo_out[7:0]  the running average (for LEDs, or for the Arduino to read back)
 *  uio_out[2]   ABOVE: the average is above the threshold right now
 *  uio_out[3]   ALARM
 *  After reset the threshold is 128.
 */
`default_nettype none

module tt_um_padi_water_alarm (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    localparam [7:0] DEFAULT_THRESHOLD = 8'd128;

    // The SAMPLE and SET lines come from outside (e.g. an Arduino), not from this chip's clock,
    // so they pass through two flip-flops first (a "synchroniser") to stay safe.
    reg [2:0] sample_sync;
    reg [1:0] set_sync;
    always @(posedge clk) begin
        if (!rst_n) begin
            sample_sync <= 3'b000;
            set_sync    <= 2'b00;
        end else begin
            sample_sync <= {sample_sync[1:0], uio_in[0]};
            set_sync    <= {set_sync[0], uio_in[1]};
        end
    end
    wire sample_edge = sample_sync[1] & ~sample_sync[2];   // rising edge, one clock long
    wire set_mode    = set_sync[1];

    // ui_in is read at the same moment as the (delayed) edge; the Arduino holds it steady
    // while SAMPLE is high, so it is stable by then.
    reg  [7:0]  threshold;
    reg  [10:0] acc;            // running average x 8 (3 extra bits so small changes aren't lost)
    reg  [4:0]  run;            // how many samples in a row the average has been above the threshold
    reg         alarm;

    wire [7:0]  avg      = acc[10:3];
    // new average x 8 = old x 8 - old + sample   (that is: move 1/8 of the way to the sample)
    wire [10:0] acc_next = acc - {3'b000, acc[10:3]} + {3'b000, ui_in};
    wire [7:0]  avg_next = acc_next[10:3];
    wire        above_next = avg_next > threshold;
    wire [4:0]  n_needed = (uio_in[7:4] == 4'd0) ? 5'd16 : {1'b0, uio_in[7:4]};

    always @(posedge clk) begin
        if (!rst_n) begin
            threshold <= DEFAULT_THRESHOLD;
            acc       <= 11'd0;
            run       <= 5'd0;
            alarm     <= 1'b0;
        end else if (sample_edge) begin
            if (set_mode) begin
                threshold <= ui_in;
            end else begin
                acc <= acc_next;
                if (above_next) begin
                    if (run != 5'd31) run <= run + 5'd1;
                    if (run + 5'd1 >= n_needed) alarm <= 1'b1;
                    // Note: when run is 31, run + 5'd1 is 0 here (5-bit sum), so this test is false.
                    // That is harmless and on purpose: by then the alarm is already 1, and it is only
                    // cleared in the else branch below. Please don't "fix" it by widening the sum.
                end else begin
                    run   <= 5'd0;
                    alarm <= 1'b0;
                end
            end
        end
    end

    assign uo_out  = avg;
    assign uio_out = {4'b0000, alarm, avg > threshold, 2'b00};
    assign uio_oe  = 8'b0000_1100;    // only uio[2] and uio[3] are outputs

    // Tiny Tapeout asks every design to use all inputs, so the tools don't warn.
    wire _unused = &{ena, uio_in[3:2], 1'b0};
endmodule

`default_nettype wire
