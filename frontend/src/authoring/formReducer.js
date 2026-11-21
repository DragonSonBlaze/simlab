import { emptyQuestion } from "./form.js";

// The only place the author form changes. Every edit in the UI dispatches one of these actions.

export const load = (form) => ({ type: "load", form });
export const setField = (field, value) => ({ type: "set_field", field, value }); // simulation, title or statement
export const setGoals = (goals) => ({ type: "set_goals", goals });
export const addQuestion = (answer_type = "numeric") => ({ type: "add_question", answer_type });
export const removeQuestion = (uid) => ({ type: "remove_question", uid });
export const moveQuestion = (uid, dir) => ({ type: "move_question", uid, dir }); // dir: -1 up, 1 down
export const updateQuestion = (uid, patch) => ({ type: "update_question", uid, patch });
// uids = the question uids in the order they were sent, so ids land on the right questions
// even if the author added or moved one while the request was running.
export const saved = (id, question_ids, uids) => ({ type: "saved", id, question_ids, uids });

export function formReducer(form, action) {
  switch (action.type) {
    case "load":
      return action.form;

    case "set_field":
      return { ...form, [action.field]: action.value };

    case "set_goals":
      return { ...form, learning_goals: action.goals };

    case "add_question":
      return { ...form, questions: [...form.questions, emptyQuestion(action.answer_type)] };

    case "remove_question":
      return { ...form, questions: form.questions.filter((q) => q.uid !== action.uid) };

    case "move_question": {
      const from = form.questions.findIndex((q) => q.uid === action.uid);
      const to = from + action.dir;
      if (from === -1 || to < 0 || to >= form.questions.length) return form;
      const questions = [...form.questions];
      [questions[from], questions[to]] = [questions[to], questions[from]];
      return { ...form, questions };
    }

    // Shallow merge: nested blocks are replaced whole, e.g. { numeric: { ...q.numeric, value } }.
    case "update_question":
      return {
        ...form,
        questions: form.questions.map((q) => (q.uid === action.uid ? { ...q, ...action.patch } : q)),
      };

    // After a save, remember the server ids so the next Save is a PUT, never a duplicate create.
    case "saved": {
      const idByUid = {};
      action.uids.forEach((uid, i) => {
        idByUid[uid] = action.question_ids?.[i];
      });
      return {
        ...form,
        id: action.id,
        questions: form.questions.map((q) => (idByUid[q.uid] ? { ...q, id: idByUid[q.uid] } : q)),
      };
    }

    default:
      throw new Error(`Unknown form action: ${action.type}`);
  }
}
