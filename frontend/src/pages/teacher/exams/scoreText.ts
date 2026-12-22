/** "7,50": two digits and a comma, as marks are written in class. */
export const scoreText = (score: number): string => score.toFixed(2).replace(".", ",");
