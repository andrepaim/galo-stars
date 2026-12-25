<div align="center">
  <img src="docs/android/galo-estrela.svg" width="72" height="72" alt="Galo Stars app icon">
  <h1>Galo Stars</h1>
  <p><strong>A rotina do pequeno atleticano.</strong></p>
  <p>Finish a task, celebrate with gold stars and catch a headline from Atlético Mineiro.</p>
  <p>
    <a href="https://github.com/andrepaim/galo-stars/actions/workflows/android.yml"><img src="https://github.com/andrepaim/galo-stars/actions/workflows/android.yml/badge.svg?branch=master" alt="Android build and tests"></a>
  </p>
  <p><a href="https://github.com/andrepaim/galo-stars/releases/tag/android-1.0.0-spark.17"><strong>Get the Android APK</strong></a> · <a href="#get-started">Getting started</a> · <a href="#build-from-source">Build from source</a></p>
</div>

<p align="center">
  <a href="screenshots/spark/entrar-spark17.png"><img src="screenshots/spark/entrar-spark17.png" width="270" alt="Galo Stars sign-in with black and white stripes, the CAM crest on a gold-ringed disc and Entrar com Google"></a>
  <a href="screenshots/spark/hoje-spark15.png"><img src="screenshots/spark/hoje-spark15.png" width="270" alt="Hoje greets Guga with an avatar and a 23-star balance. Two of six tasks are finished."></a>
</p>

I built this for my son, an Atlético Mineiro supporter. Packing a school bag and brushing your teeth are familiar parts of the day. In his routine, they belong alongside stars, match days and news from the club he loves.

## Get started

The Galo Stars Android app and website share the same black, white and gold interface and the same family data through Firebase Authentication and Cloud Firestore.

1. On Android 11 or later, install the signed APK. It updates an existing Spark installation in place. [Download the Android release](https://github.com/andrepaim/galo-stars/releases/tag/android-1.0.0-spark.17)
2. Connect to the internet, tap **Entrar com Google**, and choose the account enrolled for your family. The operator enrolls the first owner. To add a family member, the owner opens **Área dos pais → Convidar para a família** on Android, enters the Google email and selects **Filho** or **Responsável**. The person has 24 hours to sign in and accept on Android or the web. No email is sent. [Enrollment guide](firebase/README.md)
3. Open **Hoje** to see the day's tasks, progress and star balance. The same Google account can open the routine from a browser. [Open Galo Stars on the web](https://galo-stars.web.app/) · [Android pilot guide](docs/android/spark-preview.md)
4. On Android, open **Hoje** online before going offline. Tasks confirmed from the saved routine show **Aguardando sincronização** and upload when you reopen the app with a connection. A parent approves the task before the stars appear in the balance. [Using the saved routine](docs/android/spark-preview.md#complete-a-task-offline-on-android)

<p align="center">
  <a href="screenshots/spark/convidar-spark10.png"><img src="screenshots/spark/convidar-spark10.png" width="250" alt="The household owner creates a child invitation in Painel dos Pais"></a>
  <a href="screenshots/spark/aceitar-spark10.png"><img src="screenshots/spark/aceitar-spark10.png" width="250" alt="The recipient can accept, decline or switch Google accounts"></a>
</p>

## First family setup

On an empty routine, an enrolled parent can tap **Montar rotina**. Open **Gerenciar tarefas** or **Gerenciar prêmios → Catálogo** and pick a suggestion. Edit the days, times or star values and confirm to save it. Browsing suggestions makes no changes.

<p align="center">
  <img src="screenshots/spark/primeira-rotina-spark12.png" width="250" alt="Getting started with the first routine">
  <img src="screenshots/spark/profile-spark15.png" width="250" alt="Player nickname and avatar settings">
  <img src="screenshots/spark/sugestoes-spark12.png" width="250" alt="Editable task ideas for different times of day">
</p>

In **Área dos pais**, the owner can open **Perfil e família** to customize the player or remove another member. To use an independent six-digit code on Android, unlock the panel and tap **Criar PIN dos pais**. It replaces the device prompt for this account and family on this installation. Five incorrect attempts pause entry for five minutes. The panel locks when the app leaves the foreground or after 15 minutes. Keep the PIN safe. Reinstalling clears the local PIN and unsynced tasks. Give a child their own **Filho** account on a dedicated phone. Firebase permissions follow the Google account.

## Set up the weekly routine

On the parent’s Android phone, tap the crest at the top of **Hoje**, choose **Área dos pais**, unlock, and tap **Gerenciar tarefas → Nova tarefa**. Give the task a name and emoji, set its stars, choose the weekdays, and add a time if you want one. Tap **Criar tarefa**. For example, a school-bag task set for Monday through Friday appears on school days on both Android and the companion website. The family calendar uses São Paulo time.

Open a task to edit or archive it. A change applies to upcoming occurrences. A task already submitted keeps its original star value for parent approval.

<p align="center">
  <a href="screenshots/spark/tarefas-spark15.png"><img src="screenshots/spark/tarefas-spark15.png" width="270" alt="Weekly routine editor with suggestions and game-day challenges"></a>
  <a href="screenshots/spark/tarefa-spark6.png"><img src="screenshots/spark/tarefa-spark6.png" width="270" alt="Editing a recurring task with name, emoji, stars, weekday toggles and a time"></a>
</p>

## Finish a task

Tap a task and confirm with **Fiz sim!**. Once Firebase receives the submission, a gold check bursts into stars under a cheer such as **É Galo!**, and a Galo headline opens. The card carries the publisher's name, date and a link to the full article. The task awaits family approval before its stars are added to the balance.

<p align="center">
  <a href="screenshots/spark/confirmar-spark6.png"><img src="screenshots/spark/confirmar-spark6.png" width="235" alt="Confirmation sheet for Hora de brincar, worth four stars, with Não and Fiz sim!"></a>
  <a href="screenshots/spark/estrelas-spark6.png"><img src="screenshots/spark/estrelas-spark6.png" width="235" alt="É Galo! with a gold check, flying stars and +4 after submitting Hora de brincar"></a>
  <a href="screenshots/spark/manchete-spark6.png"><img src="screenshots/spark/manchete-spark6.png" width="235" alt="Notícias do Galo sheet with an Itatiaia headline about Hulk's contract and Ler artigo completo"></a>
</p>

Sent the wrong task? While connected, choose your own pending task and confirm **Retirar envio**. You can submit it again while it remains available. If the parent has already reviewed it, their decision stands.

### Share a note or photo with a parent

On Android, use **Adicionar comprovante** while online to attach a note, one photo or both before confirming. A parent can open **Ver comprovante** during review. Once the submission leaves the pending queue, the app can no longer retrieve the attachment. Firestore retains it until operator removal.

<p align="center">
  <a href="screenshots/spark/comprovante-tarefa-spark11.png"><img src="screenshots/spark/comprovante-tarefa-spark11.png" width="250" alt="Optional note and photo on the Android task confirmation sheet"></a>
  <a href="screenshots/spark/comprovante-revisao-spark11.png"><img src="screenshots/spark/comprovante-revisao-spark11.png" width="250" alt="Unlocked review of a sample note and photo"></a>
</p>

## Approve a task on your phone

On the adult’s Android phone, sign in with the Google account enrolled as the family reviewer. Tap the crest at the top of **Hoje**, choose **Área dos pais**, and unlock with the parent PIN if configured, or the phone’s PIN, pattern, or password. Choose a date to see the tasks awaiting review that day.

**Aprovar** approves the submission and credits the task’s published stars once. **Recusar** rejects it, leaves the balance unchanged and lets the child try again while the task is open. Tap **Voltar para o filho** to leave the panel. On a second Android phone, tap the crest and **Atualizar** to see the updated balance. [Reviewer enrollment](firebase/README.md#publish-a-day-and-provision-a-reviewer)

<p align="center">
  <a href="screenshots/spark/conta-spark15.png"><img src="screenshots/spark/conta-spark15.png" width="270" alt="Account sheet with Área dos pais, Meu progresso, Atualizar and Sair"></a>
  <a href="screenshots/spark/painel-spark15.png"><img src="screenshots/spark/painel-spark15.png" width="270" alt="Parent dashboard with profile, invitations, PIN controls and one task awaiting approval"></a>
</p>

## Parent dashboard on the web

On [Galo Stars](https://galo-stars.web.app/), open the crest, choose **Área dos pais** and confirm the same Google account in the popup. An enrolled parent can review submissions and private evidence, edit tasks and prizes, approve and deliver redemptions, and refund approved requests before delivery. Owners can also update the player, invite a member and remove access. Switching tabs or leaving the page locks the panel. The session lasts up to 15 minutes. Use a separate Google account for a child.

## Set up and deliver a reward

1. On the adult’s Android phone, unlock **Área dos pais** and open **Gerenciar prêmios → Catálogo → Novo prêmio**. Enter a name and cost in stars, choose an emoji, and tap **Criar prêmio**. Open a prize in the catalog to edit or archive it.
2. On Android or the companion website, the child opens **Prêmios** and taps **Resgatar** on a prize they can afford. The request records the price shown. The child keeps their stars while waiting for approval.
3. In **Gerenciar prêmios → Pedidos**, tap **Aprovar** to approve and spend the saved cost once, or **Recusar** to decline. Approval requires enough stars in the current balance. When you give the child the prize, tap **Marcar como entregue** under **Aguardando entrega**.
4. The child can follow the request in **Prêmios**: **Pedido!** while it waits, **Aprovado** until delivery, then **Prêmio entregue**, or **Pedido recusado**. On Android, tap the crest and **Atualizar** to check for a parent's decision. Each prize can have one open request. The optional **Quantidade em estoque** sets a limit. Approval uses one unit. Before delivery, **Estornar pedido** and **Confirmar estorno** return the original stars and any stock used. After delivery, refusal or a refund, the child can request an available prize again at its current price. Update all devices before using stock or refunds.

<p align="center">
  <a href="screenshots/spark/pedidos-spark6.png"><img src="screenshots/spark/pedidos-spark6.png" width="270" alt="Gerenciar prêmios on Pedidos, with a request awaiting Recusar or Aprovar and a prize awaiting delivery"></a>
  <a href="screenshots/spark/catalogo-spark15.png"><img src="screenshots/spark/catalogo-spark15.png" width="270" alt="Prize catalog with stock and matchday rewards"></a>
</p>

For [automatic PS5 delivery](firebase/ops/ps5/README.md), configure one prize with the optional worker. Tap **Aprovar** as usual. The worker adds an hour to today's allowance and marks the prize delivered after confirmation. Leave **Marcar como entregue** and **Estornar pedido** alone while it runs, unless its log says it cannot deliver the approval.

## Track progress

Tap the gold balance or **Conta e opções → Meu progresso**. See today's approvals, the weekly calendar, badges and a streak of days with approvals. The weekly goal is five active days. The statement includes earnings, purchases and refunds. [How goals and totals work](docs/android/spark-progress.md)

<p align="center">
  <img src="screenshots/spark/progresso-spark13.png" width="250" alt="A week of approvals and achievement badges">
  <img src="screenshots/spark/extrato-spark13.png" width="250" alt="Star statement with credits and spending">
</p>

## Matchdays

In **Notícias**, browse the next game and tap **Ver calendário**. In the parent panel, select a game to draft a one-day challenge or a reward. Match rewards accept requests through the end of game day in São Paulo. [Calendar and match prizes](docs/android/spark-matches.md)

<p align="center">
  <img src="screenshots/spark/news-spark14.png" width="250" alt="Club news and next match">
  <img src="screenshots/spark/premio-jogo-spark15.png" width="250" alt="Matchday prize suggestions">
  <img src="screenshots/spark/calendar-spark14.png" width="250" alt="Club calendar with opponents, dates and venues">
</p>

## Rewards and club news

The bottom menu opens **Hoje**, **Prêmios** and **Notícias**. In **Notícias**, the child can revisit the club headline between tasks, pick another story under **Mais notícias** and open the full story at the publisher.

Galo Stars checks for new headlines hourly. After a task, the most recent story your family hasn’t seen comes first. Android and the website remember which stories appeared, even after a restart. If you’ve seen them all, the least recently shown story comes back with **Já lida**. When a source is unavailable, the last successful edition stays available.

<p align="center">
  <a href="screenshots/spark/premios-spark6.png"><img src="screenshots/spark/premios-spark6.png" width="250" alt="Prêmios with Resgatar on affordable prizes, a locked prize with its progress, and requests marked Pedido!, Aprovado and Pedido recusado"></a>
</p>

The screenshots are browser captures of the interface bundled in the APK, at phone size, with a fictional household. [Official design reference](docs/android/official-design.md) · [Illustrated HTML guide](https://github.com/andrepaim/galo-stars/releases/download/android-1.0.0-spark.17/official-design.html)

## Build from source

Kotlin handles Android sign-in and Firebase access. The APK bundles the official React screens and gets its routine labels from Pronto. Use Node.js 22, JDK 21, Android SDK platform 36 and Build Tools 35.0.0. Set `ANDROID_HOME` to your SDK directory or set `sdk.dir` in `android/local.properties`.

```sh
git clone https://github.com/andrepaim/galo-stars.git
cd galo-stars
npm --prefix frontend ci
cd android
./gradlew assembleDebug testDebugUnitTest
```

The default build produces `android/spark/build/outputs/apk/debug/spark-debug.apk` for package `br.com.andrepaim.galoroutine.spark`. A build without Firebase configuration opens a setup message. To use Google sign-in with your own project, register the app and signing certificate and provide its Android configuration at build time. [Android setup and release builds](android/README.md) · [Emulator tests](android/spark/src/androidTest/README.md)

## Family backups

The [operator guide](docs/spark-operations.md) covers encrypted local backups, a daily timer, recovery into an empty destination and cleanup of old attachments. The local archive key is required to recover a household. Keep a secure copy separate from the archives. Recovery and deletion require an explicit plan confirmation.

## Existing installations

The self-hosted Node/SQLite server, its React PWA and the paired Android release candidate were retired and removed from this repository. Their last release is the `android-1.0.0-rc.1` tag. To bring a household's history from a SQLite backup of that server, start with the read-only preview. [Read-only history preview](docs/spark-history-preview.md) · [Firebase migration plan](docs/firebase-migration-plan.md)

## License and source

The shared Android code and Pronto presentation are licensed under GNU GPL version 3. Each APK release links to its matching source tag. [GPL text](android/shared/src/main/assets/licenses/GPL-3.0.txt) · [Spark notices](android/spark/src/main/assets/licenses/NOTICE.txt)
