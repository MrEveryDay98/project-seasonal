/* What tools/emulator.py needs of mGBA. */
#include <mgba/core/core.h>
#include <mgba/core/log.h>
#include <mgba/gb/core.h>
#include <mgba/internal/gb/gb.h>
#include <mgba/internal/sm83/sm83.h>
#include <stdlib.h>
#include <string.h>

#define SVBK 0xFF70
typedef void (*hook)(int bank, int address);

struct console {
	struct mCore* core;
	color_t picture[256 * 224];
	hook call;
	uint8_t hooked[0x10000];
	int hooks;
};

static void quiet(struct mLogger* l, int c, enum mLogLevel v, const char* f, va_list a) {}
static struct mLogger logger = { .log = quiet };

void* console_new(const char* rom, hook call) {
	mLogSetDefaultLogger(&logger);
	struct console* c = calloc(1, sizeof *c);
	c->core = mCoreFind(rom);
	if (!c->core || !c->core->init(c->core)) return 0;
	mCoreInitConfig(c->core, 0);
	mCoreConfigSetValue(&c->core->config, "gb.model", "CGB");
	mCoreConfigSetValue(&c->core->config, "cgb.model", "CGB");
	c->core->setVideoBuffer(c->core, c->picture, 256);
	if (!mCoreLoadFile(c->core, rom)) return 0;
	c->core->reset(c->core);
	c->call = call;
	return c;
}

void console_free(struct console* c) {
	mCoreConfigDeinit(&c->core->config);
	c->core->deinit(c->core);
	free(c);
}

static struct SM83Core* cpu(struct console* c) { return c->core->cpu; }

static void step(struct console* c) {
	struct SM83Core* s = cpu(c);
	if (c->hooks && !s->halted && c->hooked[s->pc]) c->call(s->memory.currentSegment(s, s->pc), s->pc);
	c->core->step(c->core);
}

/* The game may be at work in another bank when a frame ends. Go on until its variables
   can be seen, so that no check reads or writes the wrong ones. */
static void settle(struct console* c) {
	uint32_t now = c->core->frameCounter(c->core);
	while (c->core->frameCounter(c->core) == now && (c->core->rawRead8(c->core, SVBK, -1) & 7) > 1) step(c);
}

void console_tick(struct console* c, int frames) {
	while (frames-- > 0) {
		if (c->hooks) {
			uint32_t now = c->core->frameCounter(c->core);
			while (c->core->frameCounter(c->core) == now) step(c);
		} else c->core->runFrame(c->core);
	}
	settle(c);
}

void console_hook(struct console* c, int address, int change) {
	c->hooked[address] += change;
	c->hooks += change;
}

void console_keys(struct console* c, int keys) { c->core->setKeys(c->core, keys); }

void console_read(struct console* c, int bank, int address, int n, uint8_t* out) {
	for (; n--; ++address) *out++ = c->core->rawRead8(c->core, address, bank);
}

void console_write(struct console* c, int bank, int address, int n, const uint8_t* in) {
	for (; n--; ++address, ++in)
		if (bank < 0 && (address < 0x8000 || (address >= 0xFF00 && address < 0xFF80) || address == 0xFFFF))
			c->core->busWrite8(c->core, address, *in);
		else c->core->rawWrite8(c->core, address, bank, *in);
}

void console_registers(struct console* c, uint16_t* out) {
	struct SM83Core* s = cpu(c);
	uint16_t r[] = { s->af, s->bc, s->de, s->hl, s->sp, s->pc };
	memcpy(out, r, sizeof r);
}

void console_picture(struct console* c, uint8_t* out) {
	for (int y = 0; y < 144; ++y)
		for (int x = 0; x < 160; ++x) {
			color_t p = c->picture[y * 256 + x];
			*out++ = p & 0xF8; *out++ = p >> 8 & 0xF8; *out++ = p >> 16 & 0xF8;
		}
}

int console_state_size(struct console* c) { return c->core->stateSize(c->core); }
int console_save(struct console* c, void* out) { return c->core->saveState(c->core, out); }
int console_load(struct console* c, const void* in) { return c->core->loadState(c->core, in); }

/* The cartridge's own memory, bank after bank. The library's functions for this fail if no
   file of a saved game was opened. */
static uint8_t* sram(struct console* c) { return ((struct GB*) c->core->board)->memory.sram; }

void console_battery(struct console* c, uint8_t* out, int n) {
	for (int i = 0; sram(c) && i < n; ++i) out[i] = sram(c)[i];
}

void console_insert(struct console* c, const uint8_t* in, int n) {
	for (int i = 0; sram(c) && i < n; ++i) sram(c)[i] = in[i];
}
