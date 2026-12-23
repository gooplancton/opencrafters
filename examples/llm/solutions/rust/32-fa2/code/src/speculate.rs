//! Speculative decoding: a small draft model guesses, and the big model checks.

use crate::model::{Cache, Model};
use crate::sample::{best, probabilities, Random};

/// How many of the guesses are what the big model would have said.
pub fn count_right(guesses: &[u32], answers: &[u32]) -> usize {
    guesses.iter().zip(answers).take_while(|(guess, answer)| guess == answer).count()
}

/// Returns the tokens, and the passes through the big model after the first one.
pub fn greedy(model: &Model, draft: &Model, prompt: &[u32], k: usize, count: usize, stops: impl Fn(u32) -> bool) -> (Vec<u32>, usize) {
    let (mut cache, mut draft_cache) = (Cache::new(model), Cache::new(draft));
    let mut text = prompt.to_vec();
    text.push(best(&model.next(prompt, &mut cache)));
    let mut passes = 0;
    while text.len() < prompt.len() + count && !stops(text[text.len() - 1]) {
        let known = text.len();
        let left = prompt.len() + count - known;
        for _ in 0..k.min(left - 1) {
            let token = best(&draft.next(&text[draft_cache.length..], &mut draft_cache));
            text.push(token);
        }
        let guesses = text.split_off(known);
        // The big model hasn't seen the last token yet.
        let ids = [&text[known - 1..], &guesses].concat();
        let answers: Vec<u32> = model.logits(&ids, &mut cache, ids.len()).iter().map(|y| best(y)).collect();
        passes += 1;
        let right = count_right(&guesses, &answers);
        for answer in &answers[..=right] {
            text.push(*answer);
            if stops(*answer) {
                break;
            }
        }
        cache.truncate(known + right);
        draft_cache.truncate(known + right);
    }
    if stops(text[text.len() - 1]) {
        text.pop();
    }
    (text.split_off(prompt.len()), passes)
}

/// Prints `runs` random continuations that follow the probabilities of the big model.
pub fn sample(model: &Model, draft: &Model, prompt: &[u32], k: usize, runs: usize, count: usize) {
    let (mut cache, mut draft_cache, mut random) = (Cache::new(model), Cache::new(draft), Random::new());
    let after = |model: &Model, ids: &[u32], cache: &mut Cache| probabilities(&model.next(ids, cache), 1.0, 0);
    let first_p = after(model, prompt, &mut cache);
    let first_q = after(draft, prompt, &mut draft_cache);
    let (mut accepted, mut tried) = (0, 0);
    for _ in 0..runs {
        cache.truncate(prompt.len());
        draft_cache.truncate(prompt.len());
        let (mut out, mut p, mut q) = (Vec::new(), first_p.clone(), first_q.clone());
        while out.len() < count {
            let (mut guesses, mut qs) = (Vec::new(), Vec::new());
            for _ in 0..k.min(count - out.len()) {
                let guess = random.pick(&q);
                guesses.push(guess);
                qs.push(std::mem::replace(&mut q, after(draft, &[guess], &mut draft_cache)));
            }
            let mut ps = vec![p.clone()];
            ps.extend(model.logits(&guesses, &mut cache, guesses.len()).iter().map(|y| probabilities(y, 1.0, 0)));
            let mut right = 0;
            while right < guesses.len() {
                let guess = guesses[right] as usize;
                tried += 1;
                if random.next() * qs[right][guess] >= ps[right][guess] {
                    break;
                }
                accepted += 1;
                right += 1;
            }
            out.extend(&guesses[..right]);
            if out.len() == count {
                break;
            }
            let token = if right < guesses.len() {
                let missing: Vec<f64> = ps[right].iter().zip(&qs[right]).map(|(p, q)| (p - q).max(0.0)).collect();
                random.pick(&missing)
            } else {
                random.pick(&ps[right])
            };
            cache.truncate(prompt.len() + out.len());
            draft_cache.truncate(prompt.len() + out.len());
            out.push(token);
            p = after(model, &[token], &mut cache);
            q = after(draft, &[token], &mut draft_cache);
        }
        println!("{}", crate::join(&out));
    }
    println!("accepted: {accepted} of {tried}");
}
