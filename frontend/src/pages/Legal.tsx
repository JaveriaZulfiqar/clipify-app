import { ReactNode } from "react";

export const CONTACT_EMAIL = "javeriazulfiqar45@gmail.com";
const UPDATED = "1 December 2026";

const Shell = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="min-h-dvh bg-background text-foreground">
    <main className="mx-auto max-w-2xl px-4 py-10 sm:py-14">
      <a href="/" className="text-sm text-primary underline">← Clipify</a>
      <h1 className="mt-4 text-3xl font-bold">{title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">Last updated {UPDATED}</p>
      <div className="mt-8 space-y-8 text-[15px] leading-relaxed">{children}</div>
      <p className="mt-12 border-t pt-4 text-sm text-muted-foreground">
        Questions: <a className="text-primary underline" href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>
      </p>
    </main>
  </div>
);

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="space-y-2">
    <h2 className="text-lg font-semibold">{title}</h2>
    {children}
  </section>
);

const List = ({ items }: { items: ReactNode[] }) => (
  <ul className="list-disc space-y-1 pl-5">
    {items.map((it, i) => <li key={i}>{it}</li>)}
  </ul>
);

export const Privacy = () => (
  <Shell title="Privacy Policy">
    <p>
      Clipify turns a topic or a long video into short vertical videos and publishes them to your channels. It is a final-year
      project at COMSATS University Islamabad, run by its student developers. This page says what we collect, why, who else sees
      it, and how to have it removed.
    </p>

    <Section title="What we collect">
      <List items={[
        "Your Google account name, email address and profile picture, when you sign in with Google.",
        "If you turn on two-step sign-in: a secret used to check your codes. It is encrypted before it is stored.",
        "If you connect a YouTube channel: the channel's name and id, and the access tokens Google gives us. Tokens are encrypted before they are stored.",
        "What you make: topics, scripts, voice and video files, thumbnails, captions, brand settings, and the publishing history and analytics numbers for your videos.",
        "Basic server logs (time, address, page) used to keep the service running and to find faults.",
      ]} />
    </Section>

    <Section title="What we use YouTube permissions for">
      <p>When you connect a channel, Google asks you to approve these permissions:</p>
      <List items={[
        "Upload videos: to publish the videos you choose to publish, as unlisted unless you pick otherwise.",
        "View your YouTube account (read-only): to show which channel is connected.",
        "Manage your YouTube account (youtube.force-ssl): for the channel actions you start from the app, such as setting a thumbnail or caption on a video you published through Clipify.",
        "View YouTube Analytics reports (read-only): to show views, watch time and audience figures for your own videos.",
      ]} />
      <p>
        Clipify's use and transfer of information received from Google APIs follows the{" "}
        <a className="text-primary underline" href="https://developers.google.com/terms/api-services-user-data-policy">
          Google API Services User Data Policy
        </a>
        , including the Limited Use requirements. We use Google data only to provide the features described here. We do not sell it,
        use it for advertising, or let people read it except where needed to keep the service secure or where the law requires.
      </p>
    </Section>

    <Section title="Who else receives some of your content">
      <p>To make a video, parts of your content are sent to outside services. We send only what each one needs:</p>
      <List items={[
        "Language-model provider (Groq, and a backup provider if one is configured): your topic, script text and settings, to write and improve scripts.",
        "Pexels: search words taken from your script, to find stock footage.",
        "Image services (Pollinations, a Flux image service, Replicate): picture descriptions, to make thumbnails and generated images.",
        "Google: your approved YouTube permissions, when publishing or reading analytics, and search suggestions for trending topics.",
      ]} />
      <p>Those services have their own privacy policies. We do not send them your Google password or your access tokens.</p>
    </Section>

    <Section title="Where it is kept and for how long">
      <p>
        Data is stored on a server we run in Mumbai (Amazon Web Services, ap-south-1), with database backups kept for a limited
        period. Projects and files stay until you delete them or ask us to remove your account. Because this is a student project,
        we may stop the service at any time; if we do, we will delete stored user data.
      </p>
    </Section>

    <Section title="Your choices">
      <List items={[
        "Disconnect a channel in Clipify (Accounts page). This deletes the stored tokens for it.",
        <>
          Revoke Clipify's access at any time from your Google account:{" "}
          <a className="text-primary underline" href="https://myaccount.google.com/permissions">myaccount.google.com/permissions</a>.
        </>,
        <>
          To see, correct or delete your account and everything stored about it, email{" "}
          <a className="text-primary underline" href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>. There is no delete-account
          button yet, so we do this by hand and will confirm by reply.
        </>,
      ]} />
    </Section>

    <Section title="Children">
      <p>Clipify is not meant for anyone under 13, and we do not knowingly collect their data.</p>
    </Section>

    <Section title="Changes">
      <p>If this policy changes, the date at the top changes with it.</p>
    </Section>
  </Shell>
);

export const Terms = () => (
  <Shell title="Terms of Service">
    <p>
      These terms cover your use of Clipify. By signing in you agree to them. Clipify is a final-year project at COMSATS University
      Islamabad, so it is offered as a working prototype and not as a commercial service.
    </p>

    <Section title="What Clipify does">
      <p>
        It helps you write scripts, make voice-overs, assemble short videos and publish them to channels you connect. Parts of this
        are done by AI, so results can be wrong, repetitive or unsuitable. Read and watch everything before you publish it.
      </p>
    </Section>

    <Section title="Your responsibilities">
      <List items={[
        "You are responsible for the videos you make and publish, including the topic, claims, music and footage in them.",
        "You must follow the rules of the platform you publish to, such as YouTube's Terms of Service and Community Guidelines.",
        "Do not use Clipify for spam, harassment, misleading content, copyright infringement, or anything illegal.",
        "Only connect channels that you own or are allowed to manage.",
        "If a video uses AI-generated voices or images in a way a viewer could mistake for real, label it as the platform requires.",
      ]} />
    </Section>

    <Section title="Your content">
      <p>
        You keep ownership of what you put in and what you make. You give us permission to store and process it, and to send the
        needed parts to the outside services listed in the Privacy Policy, only so that Clipify can work for you.
      </p>
    </Section>

    <Section title="No guarantees">
      <p>
        Clipify is provided as it is. It may be slow, change, lose data, or stop, especially because it depends on free tiers of
        other services that have daily limits. Keep your own copy of anything important. To the extent the law allows, the
        developers are not liable for losses from using it, including from videos published to your channels.
      </p>
    </Section>

    <Section title="Ending access">
      <p>
        You can stop using Clipify at any time and ask us to delete your account. We can suspend access if these terms are broken or
        if we have to shut the service down.
      </p>
    </Section>

    <Section title="Law">
      <p>These terms are governed by the laws of Pakistan.</p>
    </Section>
  </Shell>
);
