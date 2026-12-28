// Questions whose buttons say what they do: "OK / Cancel" is misread in a hurry.
import { reactive } from "vue";

export const question = reactive({ open: null });

// buttons: [{ label, value, kind: "primary" | "danger" | "" }]. Closing it without an answer gives undefined.
export function ask({ title, text = "", buttons = [{ label: "OK", kind: "primary" }] }) {
  question.open?.done();
  return new Promise((resolve) => {
    const done = (value) => {
      question.open = null;
      resolve(value);
    };
    question.open = { title, text, buttons, done };
  });
}
