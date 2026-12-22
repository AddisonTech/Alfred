# Alfred

**A.L.F.R.E.D.** Adaptive Learning Framework for Reasoning, Experience and Decision Making.

A personal AI assistant with memory you own. Runs on Claude or GPT.

Alfred is two repos. This one is public and holds how the assistant works: its rules, its personality
and its memory format. The second one is yours, private, and holds what it knows about you. Both are
plain text, so you can switch models, or use two at once, and keep the same assistant.

## How it works

* **You say when.** Nothing runs in the background. Say "close out" and Alfred writes up the day.
* **You approve what sticks.** Daily logs save on their own. Permanent memory waits for your yes.
* **Every memory has a source.** Each one records where it came from, when, and whether it still holds.
* **Two models, one memory.** Each writes its own log. Neither one can cite the other as proof.

## Set it up

You need Git, Python 3, and Claude Code or Codex.

1. Clone this repo.
2. Copy the contents of `template/` into a new **private** repo named Continuum, in the same parent folder.
3. Put your own names and places in `private_terms.txt` in Continuum. The check refuses to run without it.
4. Turn on the privacy check, once per clone: `git -C Alfred config core.hooksPath .githooks`
5. Open Claude Code or Codex in the Continuum folder and say good morning.

A filled in example is in [`example/`](example). The person in it is made up.

## The app

`app/index.html` is Alfred as a page you can talk to, by typing or by voice. It opens with a short
brief: what's coming up, what's on your list and what's waiting on your yes. It runs as a Claude
artifact on your own Claude plan, so there is no API key. Its memory starts empty.

## Talking to it

* "Morning, Alfred. What have we got today?"
* "Where did we leave off with the greenhouse?"
* "Close out."

## Keeping private things private

A check runs on every commit, every commit message and every push from your clone. It blocks memory
folders, emails, phone numbers, street addresses, keys, and any name on your own private list. That
list lives in your private repo and is never copied here.

What it can't do:

* See a change made on github.com or through a connector. Those skip your machine. GitHub runs the check
  afterward, without your list, so by then the change is already public.
* Read text inside a picture or a zip, or catch something private that isn't on your list.
* Check the author name and email on your commits. Git publishes those every time.
* Stop someone who is trying to get around it. It is there for accidents.
* Run in a clone where step 4 was skipped.

Read what you are about to push.

Sending a change to this project and have no memory repo of your own? Run
`git config alfred.patternsOnly true` in your clone to use the check without a list.

## Tests

`python -m unittest discover -s tests`

## License

MIT
