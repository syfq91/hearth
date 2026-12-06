<script lang="ts">
	import { onMount } from 'svelte';
	import { api, ApiError } from '../../lib/api/client';
	import { reloadUser, session } from '../../lib/auth.svelte';
	import { COMMON_LANGUAGES } from '../../lib/languages';
	import {
		clampPreference,
		loadPlayerPreferences,
		savePlayerPreferences,
		type PlayerPreferences
	} from '../../lib/player/preferences';
	import { loadReplayGain, playerUi, setReplayGain } from '../../lib/player/ui.svelte';

	let user = $derived(session.user);

	function errorText(error: unknown): string {
		return error instanceof Error ? error.message : String(error);
	}

	// The audio dock normally loads this, but the profile page can be reached
	// directly (and the dock is hidden on video pages), so load it here too.
	loadReplayGain();

	/* ---- Playback shortcuts (local browser preferences) ---- */
	let playerPrefs = $state<PlayerPreferences>(loadPlayerPreferences());

	function updatePlayerPreference<K extends keyof PlayerPreferences>(key: K, raw: string): void {
		if (raw.trim() === '') return;
		const value = Number(raw);
		if (!Number.isFinite(value)) return;
		playerPrefs = { ...playerPrefs, [key]: clampPreference(key, value) };
		savePlayerPreferences(playerPrefs);
	}

	/* ---- Playback preferences ---- */
	let preferredAudio = $state('');
	let preferredSubtitle = $state('');
	let subtitleMode = $state<'always' | 'never' | 'smart'>('smart');
	let autoPlayNext = $state<'yes' | 'no' | 'prompt'>('prompt');
	let prefBusy = $state(false);
	let prefMessage = $state<string | null>(null);
	let prefError = $state<string | null>(null);

	$effect(() => {
		if (user) {
			preferredAudio = user.preferred_audio_language ?? '';
			preferredSubtitle = user.preferred_subtitle_language ?? '';
			subtitleMode = (user.subtitle_mode as 'always' | 'never' | 'smart') ?? 'smart';
			autoPlayNext = (user.auto_play_next as 'yes' | 'no' | 'prompt') ?? 'prompt';
		}
	});

	async function savePreferences(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		prefBusy = true;
		prefMessage = null;
		prefError = null;
		try {
			await api.patch('/users/me/preferences', {
				body: {
					preferred_audio_language: preferredAudio || null,
					preferred_subtitle_language: preferredSubtitle || null,
					subtitle_mode: subtitleMode,
					auto_play_next: autoPlayNext
				}
			});
			await reloadUser();
			prefMessage = 'Preferences saved.';
		} catch (e) {
			prefError = e instanceof Error ? e.message : String(e);
		} finally {
			prefBusy = false;
		}
	}

	/* ---- password ---- */
	let newPassword = $state('');
	let confirmPassword = $state('');
	let passwordBusy = $state(false);
	let passwordMessage = $state<string | null>(null);
	let passwordError = $state<string | null>(null);

	async function changePassword(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!user) return;
		passwordBusy = true;
		passwordMessage = null;
		passwordError = null;
		try {
			await api.post(`/users/${user.id}/password`, {
				body: { password: newPassword }
			});
			passwordMessage = 'Password updated. Existing sessions stay signed in.';
			newPassword = '';
			confirmPassword = '';
		} catch (e) {
			passwordError = e instanceof Error ? e.message : String(e);
		} finally {
			passwordBusy = false;
		}
	}

	/* ---- ListenBrainz ---- */
	let lbToken = $state('');
	let lbBusy = $state(false);
	let lbMessage = $state<string | null>(null);
	let lbError = $state<string | null>(null);

	async function saveListenBrainz(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		lbBusy = true;
		lbMessage = null;
		lbError = null;
		try {
			await api.put('/users/me/listenbrainz', { body: { token: lbToken } });
			lbMessage = 'ListenBrainz token saved.';
			lbToken = '';
		} catch (e) {
			lbError = e instanceof Error ? e.message : String(e);
		} finally {
			lbBusy = false;
		}
	}

	async function clearListenBrainz(): Promise<void> {
		lbBusy = true;
		lbError = null;
		try {
			await api.del('/users/me/listenbrainz');
			lbMessage = 'ListenBrainz disconnected.';
		} catch (e) {
			lbError = e instanceof Error ? e.message : String(e);
		} finally {
			lbBusy = false;
		}
	}

	/* ---- Simkl PIN login ---- */
	interface SimklPin {
		user_code: string;
		verification_uri: string;
		verification_uri_complete: string | null;
		interval: number;
		expires_in: number;
	}

	interface SimklSettings {
		scrobble_movies: boolean;
		scrobble_shows: boolean;
		sync_watched_marks: boolean;
		allow_rewatch: boolean;
		min_length_minutes: number;
		auto_import: boolean;
		auto_import_hours: number;
	}

	interface SimklAccount {
		id: number | null;
		name: string | null;
		plan: string | null;
		legacy: boolean;
	}

	interface SimklImportStatus {
		auto_import: boolean;
		auto_import_hours: number;
		running: boolean;
		message: string | null;
		last_import_at: string | null;
		last_import_summary: string | null;
		full_import_at: string | null;
		synced_at: string | null;
		last_auto_run_at: string | null;
	}

	let simklAvailable = $state(false);
	let simklLinked = $state(false);
	let simklBusy = $state(false);
	let simklMessage = $state<string | null>(null);
	let simklError = $state<string | null>(null);
	let simklPin = $state<SimklPin | null>(null);
	let simklSeconds = $state(0);
	let simklDeadline = 0;
	let simklFailures = 0;
	let simklAttempt: SimklPin | null = null;
	let simklPollTimer: ReturnType<typeof setTimeout> | null = null;
	let simklClockTimer: ReturnType<typeof setInterval> | null = null;
	let simklImportTimer: ReturnType<typeof setTimeout> | null = null;

	let simklAccount = $state<SimklAccount | null>(null);
	let simklAccountState = $state<'idle' | 'loading' | 'ready' | 'error'>('idle');
	let simklImportStatus = $state<SimklImportStatus | null>(null);
	let simklActionBusy = $state(false);
	let simklActionMessage = $state<string | null>(null);
	let simklActionError = $state<string | null>(null);

	let simklSettingsLoaded = $state(false);
	let scrobbleMovies = $state(true);
	let scrobbleShows = $state(true);
	let syncWatchedMarks = $state(true);
	let allowRewatch = $state(false);
	let minLengthMinutes = $state<number | null>(5);
	let autoImport = $state(false);
	let autoImportHours = $state<number | null>(24);
	let simklSettingsBusy = $state(false);
	let simklSettingsMessage = $state<string | null>(null);
	let simklSettingsError = $state<string | null>(null);

	onMount(() => {
		void loadSimklStatus();
		return () => stopSimklTimers();
	});

	function stopSimklTimers(): void {
		if (simklPollTimer !== null) {
			clearTimeout(simklPollTimer);
			simklPollTimer = null;
		}
		if (simklClockTimer !== null) {
			clearInterval(simklClockTimer);
			simklClockTimer = null;
		}
		if (simklImportTimer !== null) {
			clearTimeout(simklImportTimer);
			simklImportTimer = null;
		}
	}

	async function loadSimklStatus(): Promise<void> {
		try {
			const status = await api.get<{ linked: boolean }>('/simkl/status', { cache: false });
			simklLinked = status.linked;
			simklAvailable = true;
		} catch {
			// Plugin disabled or not configured by an administrator.
			simklAvailable = false;
			simklLinked = false;
			simklSettingsLoaded = false;
			simklAccount = null;
			simklAccountState = 'idle';
			simklImportStatus = null;
			stopSimklTimers();
			return;
		}
		if (simklLinked) {
			await loadSimklSettings();
			void loadSimklAccount();
			void loadSimklImportStatus();
		} else {
			simklAccountState = 'idle';
		}
	}

	async function loadSimklAccount(): Promise<void> {
		simklAccount = null;
		simklAccountState = 'loading';
		try {
			simklAccount = await api.get<SimklAccount>('/simkl/account', { cache: false });
			simklAccountState = 'ready';
		} catch {
			simklAccount = null;
			simklAccountState = 'error';
		}
	}

	async function loadSimklImportStatus(): Promise<void> {
		if (simklImportTimer !== null) {
			clearTimeout(simklImportTimer);
			simklImportTimer = null;
		}
		try {
			const status = await api.get<SimklImportStatus>('/simkl/import/status', { cache: false });
			if (!simklLinked) return;
			simklImportStatus = status;
			if (status.running) {
				simklImportTimer = setTimeout(() => void loadSimklImportStatus(), 3000);
			}
		} catch {
			// Older servers may not expose import status.
			simklImportStatus = null;
		}
	}

	async function syncSimkl(): Promise<void> {
		simklActionBusy = true;
		simklActionMessage = null;
		simklActionError = null;
		try {
			const result = await api.post<{ queued: number }>('/simkl/sync');
			simklActionMessage = `Queued ${result.queued} item${result.queued === 1 ? '' : 's'} for Simkl.`;
		} catch (e) {
			simklActionError = errorText(e);
		} finally {
			simklActionBusy = false;
		}
	}

	async function importSimkl(full: boolean): Promise<void> {
		simklActionBusy = true;
		simklActionMessage = null;
		simklActionError = null;
		try {
			const path = full ? '/simkl/import' : '/simkl/import/check';
			const result = await api.post<{ queued: boolean; reason: string | null }>(path);
			simklActionMessage = result.queued
				? 'Import queued.'
				: `Import not queued${result.reason ? `: ${result.reason}` : '.'}`;
			void loadSimklImportStatus();
		} catch (e) {
			simklActionError = errorText(e);
		} finally {
			simklActionBusy = false;
		}
	}

	function applySimklSettings(settings: SimklSettings): void {
		scrobbleMovies = settings.scrobble_movies;
		scrobbleShows = settings.scrobble_shows;
		syncWatchedMarks = settings.sync_watched_marks;
		allowRewatch = settings.allow_rewatch;
		minLengthMinutes = settings.min_length_minutes;
		autoImport = settings.auto_import;
		autoImportHours = settings.auto_import_hours;
		simklSettingsLoaded = true;
	}

	async function loadSimklSettings(): Promise<void> {
		try {
			applySimklSettings(await api.get<SimklSettings>('/simkl/settings', { cache: false }));
		} catch (e) {
			simklSettingsError = errorText(e);
		}
	}

	async function saveSimklSettings(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		simklSettingsBusy = true;
		simklSettingsMessage = null;
		simklSettingsError = null;
		try {
			const saved = await api.put<SimklSettings>('/simkl/settings', {
				body: {
					scrobble_movies: scrobbleMovies,
					scrobble_shows: scrobbleShows,
					sync_watched_marks: syncWatchedMarks,
					allow_rewatch: allowRewatch,
					min_length_minutes: minLengthMinutes ?? 0,
					auto_import: autoImport,
					auto_import_hours: autoImportHours ?? 1
				}
			});
			applySimklSettings(saved);
			simklSettingsMessage = 'Simkl sync settings saved.';
		} catch (e) {
			simklSettingsError = errorText(e);
		} finally {
			simklSettingsBusy = false;
		}
	}

	function resetSimklLogin(): void {
		stopSimklTimers();
		simklAttempt = null;
		simklPin = null;
	}

	async function startSimklLogin(): Promise<void> {
		simklBusy = true;
		simklMessage = null;
		simklError = null;
		resetSimklLogin();
		try {
			const pin = await api.post<SimklPin>('/simkl/link/start');
			simklAttempt = pin;
			simklPin = pin;
			simklDeadline = Date.now() + pin.expires_in * 1000;
			simklSeconds = pin.expires_in;
			simklFailures = 0;
			simklClockTimer = setInterval(() => {
				simklSeconds = Math.max(0, Math.round((simklDeadline - Date.now()) / 1000));
			}, 1000);
			scheduleSimklPoll(pin, Math.max(5, pin.interval));
		} catch (e) {
			simklError = errorText(e);
		} finally {
			simklBusy = false;
		}
	}

	function scheduleSimklPoll(pin: SimklPin, delay: number): void {
		if (simklAttempt !== pin) return;
		simklPollTimer = setTimeout(() => void pollSimklLogin(pin), delay * 1000);
	}

	function expireSimklLogin(message: string): void {
		resetSimklLogin();
		simklError = message;
	}

	async function pollSimklLogin(pin: SimklPin): Promise<void> {
		simklPollTimer = null;
		if (simklAttempt !== pin) return;
		try {
			const result = await api.post<{
				linked: boolean;
				pending: boolean;
				interval: number | null;
			}>('/simkl/link/complete');
			if (simklAttempt !== pin) return;
			simklFailures = 0;
			if (result.linked) {
				resetSimklLogin();
				simklLinked = true;
				void loadSimklSettings();
				void loadSimklAccount();
				void loadSimklImportStatus();
				simklMessage = 'Simkl connected. Watch status now syncs.';
				return;
			}
			if (simklSeconds <= 0) {
				expireSimklLogin('The PIN expired. Start again.');
				return;
			}
			scheduleSimklPoll(pin, Math.max(5, result.interval ?? pin.interval));
		} catch (e) {
			if (simklAttempt !== pin) return;
			if (
				e instanceof ApiError &&
				(e.code === 'simkl_link_expired' || e.code === 'simkl_link_missing')
			) {
				expireSimklLogin('The PIN expired. Start again.');
				return;
			}
			simklFailures += 1;
			if (simklFailures < 3 && simklSeconds > 0) {
				scheduleSimklPoll(pin, Math.max(5, pin.interval));
				return;
			}
			const message = errorText(e);
			resetSimklLogin();
			simklError = message;
		}
	}

	async function cancelSimklLogin(): Promise<void> {
		resetSimklLogin();
		simklMessage = 'Simkl login cancelled.';
		simklError = null;
		try {
			await api.post('/simkl/link/cancel');
		} catch {
			// Nothing to cancel if the pending code already expired.
		}
	}

	async function disconnectSimkl(): Promise<void> {
		simklBusy = true;
		simklMessage = null;
		simklError = null;
		try {
			await api.del('/simkl/link');
			simklLinked = false;
			simklSettingsLoaded = false;
			simklSettingsMessage = null;
			simklSettingsError = null;
			simklAccount = null;
			simklAccountState = 'idle';
			simklImportStatus = null;
			simklActionMessage = null;
			simklActionError = null;
			stopSimklTimers();
			simklMessage = 'Simkl disconnected.';
		} catch (e) {
			simklError = errorText(e);
		} finally {
			simklBusy = false;
		}
	}
</script>

<svelte:head>
	<title>Profile · Hearth</title>
</svelte:head>

<h1>Profile</h1>

{#if user}
	<section class="card" aria-labelledby="account-heading">
		<h2 id="account-heading">Account</h2>
		<dl>
			<div>
				<dt>Username</dt>
				<dd>{user.username}</dd>
			</div>
			<div>
				<dt>Role</dt>
				<dd>{user.role}</dd>
			</div>
			<div>
				<dt>Member since</dt>
				<dd>{new Date(user.created_at).toLocaleDateString()}</dd>
			</div>
		</dl>
	</section>

	<section class="card" aria-labelledby="history-heading">
		<h2 id="history-heading">History</h2>
		<p class="hint">See everything you have played or marked as watched.</p>
		<a class="ghost" href="/profile/history">View history</a>
	</section>

	<section class="card" aria-labelledby="pref-heading">
		<h2 id="pref-heading">Playback preferences</h2>
		<form class="stack" onsubmit={savePreferences}>
			<label>
				<span>Preferred audio language</span>
				<select bind:value={preferredAudio}>
					<option value="">Default / Original</option>
					{#each COMMON_LANGUAGES as lang (lang.code)}
						<option value={lang.code}>{lang.label} ({lang.code})</option>
					{/each}
				</select>
			</label>
			<label>
				<span>Preferred subtitle language</span>
				<select bind:value={preferredSubtitle}>
					<option value="">None / Off</option>
					{#each COMMON_LANGUAGES as lang (lang.code)}
						<option value={lang.code}>{lang.label} ({lang.code})</option>
					{/each}
				</select>
			</label>
			<label>
				<span>Subtitle display</span>
				<select bind:value={subtitleMode}>
					<option value="smart">Smart (when audio is foreign)</option>
					<option value="always">Always show</option>
					<option value="never">Never show</option>
				</select>
			</label>
			<label>
				<span>Auto-play next episode</span>
				<select bind:value={autoPlayNext}>
					<option value="prompt">Prompt (ask when episode ends)</option>
					<option value="yes">Yes (play next automatically)</option>
					<option value="no">No (do not play next)</option>
				</select>
			</label>
			<button type="submit" disabled={prefBusy}>
				{prefBusy ? 'Saving…' : 'Save preferences'}
			</button>
			{#if prefMessage}
				<p class="ok" role="status">{prefMessage}</p>
			{/if}
			{#if prefError}
				<p class="err" role="alert">{prefError}</p>
			{/if}
		</form>
	</section>

	<section class="card" aria-labelledby="shortcuts-heading">
		<h2 id="shortcuts-heading">Playback shortcuts</h2>
		<p class="hint">Stored in this browser.</p>
		<div class="stack">
			<label>
				<span>Forward skip (s)</span>
				<input
					type="number"
					min="1"
					max="120"
					step="1"
					value={playerPrefs.skip_forward_seconds}
					aria-label="Forward skip seconds"
					oninput={(e) => updatePlayerPreference('skip_forward_seconds', e.currentTarget.value)}
				/>
			</label>
			<label>
				<span>Replay skip (s)</span>
				<input
					type="number"
					min="1"
					max="120"
					step="1"
					value={playerPrefs.skip_back_seconds}
					aria-label="Replay skip seconds"
					oninput={(e) => updatePlayerPreference('skip_back_seconds', e.currentTarget.value)}
				/>
			</label>
			<label>
				<span>Chrome delay (ms)</span>
				<input
					type="number"
					min="1000"
					max="10000"
					step="100"
					value={playerPrefs.chrome_hide_ms}
					aria-label="Chrome hide delay milliseconds"
					oninput={(e) => updatePlayerPreference('chrome_hide_ms', e.currentTarget.value)}
				/>
			</label>
		</div>
	</section>

	<section class="card" aria-labelledby="music-heading">
		<h2 id="music-heading">Music playback</h2>
		<label class="toggle">
			<input
				type="checkbox"
				aria-label="ReplayGain volume leveling"
				checked={playerUi.replayGain}
				onchange={(event) => setReplayGain(event.currentTarget.checked)}
			/>
			<span>
				<strong>ReplayGain volume leveling</strong>
				<small>
					Normalize track loudness using ReplayGain tags. Stored in this browser; on mobile it
					can stop music from playing in the background.
				</small>
			</span>
		</label>
	</section>

	<section class="card" aria-labelledby="password-heading">
		<h2 id="password-heading">Change password</h2>
		<form class="stack" onsubmit={changePassword}>
			<label>
				<span>New password</span>
				<input type="password" bind:value={newPassword} required minlength={8} autocomplete="new-password" />
			</label>
			<label>
				<span>Confirm new password</span>
				<input type="password" bind:value={confirmPassword} required minlength={8} autocomplete="new-password" />
			</label>
			<button type="submit" disabled={passwordBusy || newPassword !== confirmPassword}>
				{passwordBusy ? 'Saving…' : 'Update password'}
			</button>
			{#if newPassword && confirmPassword && newPassword !== confirmPassword}
				<p class="hint" role="status">Passwords do not match yet.</p>
			{/if}
			{#if passwordMessage}
				<p class="ok" role="status">{passwordMessage}</p>
			{/if}
			{#if passwordError}
				<p class="err" role="alert">{passwordError}</p>
			{/if}
		</form>
	</section>

	<section class="card" aria-labelledby="lb-heading">
		<h2 id="lb-heading">ListenBrainz</h2>
		<p class="hint">Scrobble plays to ListenBrainz with a personal access token.</p>
		<form class="row" onsubmit={saveListenBrainz}>
			<label class="grow">
				<span>Token</span>
				<input type="password" bind:value={lbToken} placeholder="lb_…" autocomplete="off" />
			</label>
			<button type="submit" disabled={lbBusy || lbToken.length === 0}>Save</button>
			<button type="button" class="ghost" onclick={clearListenBrainz} disabled={lbBusy}>
				Disconnect
			</button>
		</form>
		{#if lbMessage}
			<p class="ok" role="status">{lbMessage}</p>
		{/if}
		{#if lbError}
			<p class="err" role="alert">{lbError}</p>
		{/if}
	</section>

	{#if simklAvailable}
		<section class="card" aria-labelledby="simkl-heading">
			<h2 id="simkl-heading">
				Simkl
				<span class="status-pill" class:on={simklLinked}>
					{simklPin ? 'Linking…' : simklLinked ? 'Connected' : 'Not connected'}
				</span>
			</h2>
			{#if simklPin}
				<p class="hint">
					Open
					<a href={simklPin.verification_uri} target="_blank" rel="noopener">simkl.com/pin</a>
					and enter this PIN:
				</p>
				<p class="pin" aria-label="Simkl PIN">{simklPin.user_code}</p>
				{#if simklPin.verification_uri_complete}
					<p class="hint">
						<a
							href={simklPin.verification_uri_complete}
							target="_blank"
							rel="noopener">Or open the login with the PIN filled in</a
						>
					</p>
				{/if}
				<p class="hint" role="status">
					Waiting for approval. PIN expires in {simklSeconds}s.
				</p>
				<button type="button" class="ghost" onclick={cancelSimklLogin}>Cancel</button>
			{:else if simklLinked}
				<p class="hint simkl-account">
					{#if simklAccount && (simklAccount.id !== null || simklAccount.name)}
						Connected as
						{#if simklAccount.id !== null}
							<a href="https://simkl.com/" target="_blank" rel="noopener">
								{simklAccount.name ?? `Simkl #${simklAccount.id}`}
							</a>{#if simklAccount.plan} ({simklAccount.plan}){/if}.
						{:else}
							{simklAccount.name}{#if simklAccount.plan} ({simklAccount.plan}){/if}.
						{/if}
					{:else if simklAccountState === 'loading' || simklAccountState === 'idle'}
						Connected to Simkl. Loading account details…
					{:else}
						Connected to Simkl. Account details unavailable.
						<button type="button" class="text-button" onclick={() => void loadSimklAccount()}>
							Retry
						</button>
					{/if}
				</p>
				<div class="row">
					<button type="button" class="ghost" onclick={startSimklLogin} disabled={simklBusy}>
						{simklBusy ? 'Starting…' : 'Reconnect'}
					</button>
					<button type="button" class="ghost" onclick={disconnectSimkl} disabled={simklBusy}>
						Disconnect
					</button>
				</div>
				<div class="row simkl-actions">
					<button type="button" class="ghost" onclick={syncSimkl} disabled={simklActionBusy}>
						Sync now to Simkl
					</button>
					<button
						type="button"
						class="ghost"
						onclick={() => void importSimkl(false)}
						disabled={simklActionBusy}
					>
						Import changes since last import
					</button>
					<button
						type="button"
						class="ghost"
						onclick={() => void importSimkl(true)}
						disabled={simklActionBusy}
					>
						Reset and re-import fully
					</button>
				</div>
				{#if simklActionMessage}
					<p class="ok" role="status">{simklActionMessage}</p>
				{/if}
				{#if simklActionError}
					<p class="err" role="alert">{simklActionError}</p>
				{/if}
				{#if simklImportStatus}
					<div class="simkl-import-status" role="status">
						{#if simklImportStatus.running}
							<p class="hint">Import running…</p>
						{/if}
						{#if simklImportStatus.message}
							<p class="hint">{simklImportStatus.message}</p>
						{/if}
						{#if simklImportStatus.last_import_summary}
							<p class="hint">Last import: {simklImportStatus.last_import_summary}</p>
						{/if}
					</div>
				{/if}
				{#if simklSettingsLoaded}
					<form class="stack simkl-settings" onsubmit={saveSimklSettings}>
						<h3>Sync settings</h3>
						<label class="toggle">
							<input type="checkbox" bind:checked={scrobbleMovies} />
							<span>
								<strong>Scrobble movies</strong>
								<small>Send movie watches to Simkl.</small>
							</span>
						</label>
						<label class="toggle">
							<input type="checkbox" bind:checked={scrobbleShows} />
							<span>
								<strong>Scrobble shows</strong>
								<small>Send series, season and episode watches to Simkl.</small>
							</span>
						</label>
						<label class="toggle">
							<input type="checkbox" bind:checked={syncWatchedMarks} />
							<span>
								<strong>Mirror manual watched marks</strong>
								<small>Sync watched/unwatched toggles you make in Hearth.</small>
							</span>
						</label>
						<label class="toggle">
							<input type="checkbox" bind:checked={allowRewatch} />
							<span>
								<strong>Log rewatches</strong>
								<small>Requires Simkl Pro or VIP.</small>
							</span>
						</label>
						<label class="toggle">
							<input type="checkbox" bind:checked={autoImport} />
							<span>
								<strong>Auto-import Simkl history</strong>
								<small>Mark items played in Hearth on a fixed interval.</small>
							</span>
						</label>
						<div class="row">
							<label class="grow">
								<span>Minimum runtime (minutes)</span>
								<input type="number" min="0" max="600" bind:value={minLengthMinutes} />
							</label>
							<label class="grow">
								<span>Auto-import interval (hours)</span>
								<input type="number" min="1" max="168" bind:value={autoImportHours} />
							</label>
						</div>
						<button type="submit" disabled={simklSettingsBusy}>
							{simklSettingsBusy ? 'Saving…' : 'Save sync settings'}
						</button>
						{#if simklSettingsMessage}
							<p class="ok" role="status">{simklSettingsMessage}</p>
						{/if}
						{#if simklSettingsError}
							<p class="err" role="alert">{simklSettingsError}</p>
						{/if}
					</form>
				{:else if simklSettingsError}
					<p class="err" role="alert">{simklSettingsError}</p>
				{/if}
			{:else}
				<p class="hint">Connect with a PIN, then approve it on Simkl. This page polls automatically.</p>
				<button type="button" class="ghost" onclick={startSimklLogin} disabled={simklBusy}>
					{simklBusy ? 'Starting…' : 'Connect with PIN'}
				</button>
			{/if}
			{#if simklMessage}
				<p class="ok" role="status">{simklMessage}</p>
			{/if}
			{#if simklError}
				<p class="err" role="alert">{simklError}</p>
			{/if}
		</section>
	{/if}
{:else}
	<p class="hint">Sign in to manage your profile.</p>
{/if}

<style>
	.card {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 1.25rem;
		margin-bottom: 1.25rem;
		max-width: 40rem;
	}

	.card h2 {
		font-size: 1.05rem;
		margin-bottom: 0.75rem;
	}

	.status-pill {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		margin-left: 0.5rem;
		padding: 0.15rem 0.5rem;
		border: 1px solid var(--border);
		border-radius: 999px;
		background: var(--surface-2);
		color: var(--muted);
		font-size: 0.75rem;
		font-weight: 600;
		vertical-align: middle;
	}

	.status-pill::before {
		content: '';
		width: 0.45rem;
		height: 0.45rem;
		border-radius: 50%;
		background: currentColor;
	}

	.status-pill.on {
		border-color: #22c55e;
		color: #4ade80;
	}

	.simkl-account {
		margin-top: 0;
	}

	.text-button {
		background: none;
		border: 0;
		padding: 0;
		color: var(--accent);
		font: inherit;
		cursor: pointer;
		text-decoration: underline;
	}

	dl {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: 0.35rem 1rem;
		margin: 0;
	}

	dl > div {
		display: contents;
	}

	dt {
		color: var(--muted);
	}

	dd {
		margin: 0;
	}

	.stack {
		display: flex;
		flex-direction: column;
		gap: 0.75rem;
	}

	.row {
		display: flex;
		flex-wrap: wrap;
		align-items: flex-end;
		gap: 0.75rem;
	}

	.toggle {
		flex-direction: row;
		align-items: flex-start;
		gap: 0.65rem;
		color: var(--text);
		cursor: pointer;
	}

	.toggle input[type='checkbox'] {
		flex: 0 0 auto;
		width: 1rem;
		height: 1rem;
		margin: 0.1rem 0 0;
		padding: 0;
		border: 0;
		background: transparent;
		accent-color: var(--accent);
		cursor: pointer;
	}

	.toggle span {
		display: flex;
		flex-direction: column;
		gap: 0.2rem;
	}

	.toggle small {
		color: var(--muted);
		font-size: 0.85rem;
		line-height: 1.4;
	}

	.grow {
		flex: 1;
		min-width: 14rem;
	}

	label {
		display: flex;
		flex-direction: column;
		gap: 0.25rem;
		font-size: 0.85rem;
		color: var(--muted);
	}

	input,
	select {
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 6px;
		padding: 0.5rem 0.6rem;
		color: var(--text);
	}

	button[type='submit'] {
		background: var(--accent);
		color: var(--accent-contrast);
		font-weight: 600;
		border: 0;
		border-radius: var(--radius);
		padding: 0.55rem 1.2rem;
		cursor: pointer;
		align-self: flex-start;
	}

	button[type='submit']:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.row button[type='submit'] {
		align-self: flex-end;
	}

	.ghost {
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.55rem 1rem;
		cursor: pointer;
		text-decoration: none;
	}

	.simkl-actions {
		margin-top: 0.75rem;
	}

	.simkl-import-status {
		margin-top: 0.75rem;
		padding-top: 0.75rem;
		border-top: 1px solid var(--border);
	}

	.simkl-settings {
		margin-top: 1rem;
		padding-top: 1rem;
		border-top: 1px solid var(--border);
	}

	.simkl-settings h3 {
		font-size: 0.95rem;
		margin: 0;
	}

	.hint {
		color: var(--muted);
		font-size: 0.9rem;
	}

	.pin {
		font-family: ui-monospace, monospace;
		font-size: 1.6rem;
		font-weight: 700;
		letter-spacing: 0.12em;
		margin: 0.5rem 0;
	}

	.ok {
		color: var(--accent);
		font-size: 0.9rem;
	}

	.err {
		color: var(--danger);
		font-size: 0.9rem;
	}
</style>
