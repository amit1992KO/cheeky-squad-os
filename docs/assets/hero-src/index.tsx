import { type Act, Bar, Caret, Count, Prompt, Stage, Window } from "../../kit";
import type { HTMLAttributes } from "react";
import "./hero.css";

// Squad OS README hero. A terminal session: squad-onboard holds five open
// seats, one measurable goal is typed, and the seats fill one by one until
// Seats: 5/5. Each seat names its role (the owner) and the files it may
// write (the boundary).
//
// Layout: fade crop (examples/fade-crop). The terminal is inset top and
// sides and dissolves at its foot over empty terminal, so it sits on a white
// or a near-black README page without a plate.
// Motion: borrowed from examples/ai-chat (a prompt typed and sent, the answer
// arriving in place). The seats are reserved from the first frame, so the
// card never changes height: each one fills where it stands. The loop resets
// on a visible cause: Cmd+K clears the terminal, as a real one does.
//
// Real strings: the command, the goal, "Squad", Seats: n/5, the five role
// names and their five file scopes. All of them match README.md and
// examples/full-funnel-agency.md. Kettleworks is fictional.

// Open seats: one faint line on the terminal, the same in either page theme
const OPEN = { background: "rgba(255, 255, 255, 0.08)" };

const COMMAND = "/squad-os:squad-onboard";
const GOAL =
	"Get Kettleworks' acquisition cost to $58 or under by mid-November.";

const SEATS = [
	{ role: "studio-producer", scope: "program", bar: [118, 176] },
	{ role: "performance-media-buyer", scope: "media", bar: [176, 152] },
	{ role: "creative-strategist", scope: "creative", bar: [142, 184] },
	{ role: "tracking-analyst", scope: "measurement", bar: [128, 206] },
	{ role: "lifecycle-organic-marketer", scope: "lifecycle", bar: [196, 168] },
] as const;

type S = {
	typed: string;
	sent: boolean;
	seats: number;
	/** The cleared screen, held over the fresh one while it fades out */
	ghost: boolean;
};

const initial: S = { typed: "", sent: false, seats: 0, ghost: false };
const poster: S = { typed: GOAL, sent: true, seats: SEATS.length, ghost: false };

async function script(a: Act<S>) {
	await a.wait(600);
	a.mark("type");
	await a.type("typed", GOAL, { interval: 30 });
	await a.wait(300);
	await a.key("enter");
	a.put({ sent: true });
	await a.wait(450);
	a.mark("seats");
	for (let i = 1; i <= SEATS.length; i++) {
		a.put({ seats: i });
		await a.wait(i === SEATS.length ? 300 : 480);
	}
	a.mark("payoff");
	await a.wait(3000);
	// The reset has a cause: Cmd+K clears the screen. The filled squad is
	// copied to a layer that fades out while the onboarding prompt, with its
	// five open seats, fades in under it: the data goes back while hidden and
	// the screen is never blank.
	a.mark("clear");
	await a.key("cmd+k");
	a.snap({ ...initial, ghost: true });
	await a.wait(40);
	a.put({ ghost: false });
	await a.wait(700);
}

export default function SquadHero() {
	return (
		<Stage
			width={830}
			height={440}
			initial={initial}
			poster={poster}
			script={script}
			className="sq"
		>
			{(s) => (
				<div className="sq-mask">
					<Window chrome="terminal" title="kettleworks" className="sq-win">
						<Prompt path="kettleworks" className="sq-cmd">
							{COMMAND}
						</Prompt>
						<div className="sq-screen">
							<Output s={s} className="sq-out" data-hidden={s.ghost || undefined} />
							<Output
								s={poster}
								className="sq-out sq-ghost"
								data-hidden={!s.ghost || undefined}
								aria-hidden
							/>
						</div>
					</Window>
				</div>
			)}
		</Stage>
	);
}

function Output({
	s,
	...rest
}: { s: S } & HTMLAttributes<HTMLDivElement>) {
	return (
		<div {...rest}>
			<Prompt path="goal" className="sq-goal">
				<span data-typing>{s.typed}</span>
				{!s.sent && (
					<Caret still={s.typed.length > 0 && s.typed.length < GOAL.length} />
				)}
			</Prompt>
			<div className="sq-card">
				<div className="sq-head">
					<span className="sq-title">Squad</span>
					<span
						className="sq-count"
						data-full={s.seats === SEATS.length || undefined}
					>
						<span className="sq-count-label">Seats:</span>
						<Count
							className="sq-count-num"
							value={s.seats}
							format={(n) => `${Math.round(n)}/5`}
							duration={360}
						/>
						<span className="sq-pips" aria-hidden>
							{SEATS.map((seat, i) => (
								<span
									key={seat.role}
									className="sq-pip"
									data-on={i < s.seats || undefined}
								/>
							))}
						</span>
					</span>
				</div>
				<div className="sq-rows">
					{SEATS.map((seat, i) => (
						<div
							key={seat.role}
							className="sq-row"
							data-on={i < s.seats || undefined}
						>
							<span className="sq-idx">{i + 1}</span>
							<span className="sq-cell">
								<Bar
									className="sq-open"
									style={OPEN} w={seat.bar[0]} h={7} r={3.5} />
								<span className="sq-fill sq-role">{seat.role}</span>
							</span>
							<span className="sq-cell">
								<Bar
									className="sq-open"
									style={OPEN} w={seat.bar[1]} h={7} r={3.5} />
								<span className="sq-fill sq-scope">
									<span className="sq-owns">owns</span>
									{" deliverables/"}
									<span className="sq-dir">{seat.scope}</span>
									{"/**"}
								</span>
							</span>
						</div>
					))}
				</div>
			</div>
			{/* The command returns: the next prompt, under the full squad */}
			<Prompt
				path="kettleworks"
				className="sq-next"
				data-on={s.seats === SEATS.length || undefined}
			>
				<Caret />
			</Prompt>
		</div>
	);
}
