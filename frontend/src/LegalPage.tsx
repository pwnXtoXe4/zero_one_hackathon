/**
 * Legal scaffold: ?view=impressum and ?view=datenschutz.
 *
 * DELIBERATELY marked as ENTWURF with [TODO] placeholders — nothing here may
 * claim to be final legal text until the owner data is filled in. Structure
 * follows §5 ECG (Impressum) and a DSGVO basic notice for a static site with
 * server logfiles only (hosting: Internex GmbH, Austria), no cookies, no
 * trackers, fonts self-hosted.
 */

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-bg text-ink">
      <header className="border-b border-border bg-surface/70">
        <div className="mx-auto flex max-w-[840px] flex-wrap items-center justify-between gap-3 px-6 py-4">
          <a href="/" className="font-display text-lg font-semibold tracking-tight text-ink no-underline">
            CarbonCue
          </a>
          <a href="/" className="text-sm text-muted underline-offset-2 hover:text-ink hover:underline">
            ← zurück zur Startseite
          </a>
        </div>
      </header>
      <main className="mx-auto max-w-[840px] px-6 py-8">
        <div className="mb-6 rounded-lg border border-amber/40 bg-amber/10 px-4 py-3 text-sm text-ink/85">
          <span className="font-semibold" style={{ color: '#9A6300' }}>ENTWURF</span> — diese Seite ist ein
          Platzhalter-Gerüst. Alle mit <span className="font-mono text-xs">[TODO]</span> markierten Angaben müssen vor
          dem produktiven Betrieb ausgefüllt und rechtlich geprüft werden.
        </div>
        <h1 className="font-display text-hero font-semibold text-ink">{title}</h1>
        <div className="prose-legal mt-6 flex flex-col gap-5 text-body text-ink/85">{children}</div>
        <footer className="mt-10 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-border pt-4 text-[11px] text-muted">
          <a href="/" className="underline-offset-2 hover:text-ink hover:underline">Startseite</a>
          <a href="?view=impressum" className="underline-offset-2 hover:text-ink hover:underline">Impressum</a>
          <a href="?view=datenschutz" className="underline-offset-2 hover:text-ink hover:underline">Datenschutz</a>
        </footer>
      </main>
    </div>
  )
}

function Section({ heading, children }: { heading: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-1.5 font-display text-base font-semibold text-ink">{heading}</h2>
      <div className="flex flex-col gap-2">{children}</div>
    </section>
  )
}

function Todo({ label }: { label: string }) {
  return (
    <span className="rounded bg-amber/15 px-1.5 py-0.5 font-mono text-xs" style={{ color: '#9A6300' }}>
      [TODO: {label}]
    </span>
  )
}

export function ImpressumPage() {
  return (
    <Shell title="Impressum">
      <p className="text-sm text-muted">Offenlegung gemäß §5 E-Commerce-Gesetz (ECG) und §25 Mediengesetz.</p>

      <Section heading="Diensteanbieter">
        <p>
          Name / Firma: <Todo label="OWNER — Name bzw. Firmenwortlaut" />
        </p>
        <p>
          Rechtsform: <Todo label="z. B. Einzelunternehmen / GmbH" />
        </p>
        <p>
          Anschrift: <Todo label="Straße, PLZ, Ort, Österreich" />
        </p>
        <p>
          E-Mail: <Todo label="E-Mail-Adresse" /> (Platzhalter-Kontakt:{' '}
          <a className="text-signal underline-offset-2 hover:underline" href="mailto:kontakt@carboncue.at">kontakt@carboncue.at</a>)
        </p>
        <p>
          UID-Nummer (falls vorhanden): <Todo label="UID / ATU-Nummer oder Zeile entfernen" />
        </p>
        <p>
          Unternehmensgegenstand: Software-Demonstration — Entscheidungsunterstützung für die Beschaffung von
          EU-ETS-Emissionszertifikaten (keine Anlageberatung, kein Handel).
        </p>
      </Section>

      <Section heading="Haftungshinweis (Entwurf)">
        <p>
          Die auf dieser Website gezeigten Inhalte sind eine technische Demo mit Snapshot-Daten. Sie stellen keine
          Rechts-, Steuer- oder Anlageberatung dar und sind keine Aufforderung zum Kauf oder Verkauf von
          Emissionszertifikaten. Trotz sorgfältiger Erstellung wird keine Gewähr für Richtigkeit, Vollständigkeit und
          Aktualität übernommen.
        </p>
      </Section>

      <Section heading="Streitbeilegung (Entwurf)">
        <p>
          Verbraucher haben die Möglichkeit, Beschwerden an die Online-Streitbeilegungsplattform der EU zu richten.
          <Todo label="prüfen, ob B2C überhaupt zutrifft; sonst Abschnitt entfernen" />
        </p>
      </Section>
    </Shell>
  )
}

export function DatenschutzPage() {
  return (
    <Shell title="Datenschutzerklärung">
      <p className="text-sm text-muted">Informationen gemäß Art. 13 DSGVO — Basistext für eine statische Website.</p>

      <Section heading="Verantwortlicher">
        <p>
          <Todo label="OWNER — Name, Anschrift, E-Mail (identisch mit Impressum)" />
        </p>
      </Section>

      <Section heading="Hosting und Server-Logfiles">
        <p>
          Diese Website wird bei der Internex GmbH (Österreich) gehostet. Beim Aufruf der Seite verarbeitet der
          Hosting-Provider technisch notwendige Daten in Server-Logfiles: IP-Adresse, Datum und Uhrzeit des Zugriffs,
          aufgerufene Datei, übertragene Datenmenge, Referrer-URL sowie Browser- und Betriebssystem-Kennung
          (User-Agent).
        </p>
        <p>
          Rechtsgrundlage ist unser berechtigtes Interesse an einem sicheren und stabilen Betrieb der Website
          (Art. 6 Abs. 1 lit. f DSGVO). Die Logfiles werden nach <Todo label="Aufbewahrungsdauer beim Hoster prüfen" />{' '}
          gelöscht und nicht mit anderen Datenquellen zusammengeführt.
        </p>
      </Section>

      <Section heading="Keine Cookies, keine Tracker">
        <p>
          Diese Website setzt keine Cookies, verwendet keine Analyse- oder Tracking-Dienste und bindet keine
          Social-Media-Plugins ein. Es findet keine Profilbildung statt.
        </p>
      </Section>

      <Section heading="Schriftarten lokal gehostet">
        <p>
          Die verwendeten Schriftarten (Hanken Grotesk, IBM Plex Mono) werden lokal von unserem Server geladen. Beim
          Aufruf der Seite wird keine Verbindung zu Servern von Google oder anderen Schriften-Anbietern aufgebaut.
        </p>
      </Section>

      <Section heading="Kontakt per E-Mail">
        <p>
          Wenn Sie uns per E-Mail kontaktieren, verarbeiten wir die übermittelten Daten (E-Mail-Adresse, Inhalt der
          Nachricht) zur Bearbeitung Ihrer Anfrage (Art. 6 Abs. 1 lit. b bzw. f DSGVO).
        </p>
      </Section>

      <Section heading="Ihre Rechte">
        <p>
          Sie haben das Recht auf Auskunft, Berichtigung, Löschung, Einschränkung der Verarbeitung,
          Datenübertragbarkeit und Widerspruch. Sie können sich außerdem bei der österreichischen Datenschutzbehörde
          (dsb.gv.at) beschweren.
        </p>
      </Section>

      <p className="text-xs text-muted">
        Stand: <Todo label="Datum bei Finalisierung eintragen" /> — dieser Text ist ein ENTWURF und ersetzt keine
        Rechtsberatung.
      </p>
    </Shell>
  )
}
